"""FastAPI entry point. Run: uvicorn app.main:app --reload (from backend/)."""
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from . import macro as macro_mod
from .auth import ClerkAuth, User, make_dependencies
from .schemas import (AssessRequest, Assessment, AssessmentSummary, FormSpec, Health, MacroHistory, MacroStatus, MacroValue,
                      Me, ModelInfo, Ok, RefreshResponse, Stats)
from .service import InputError, Service

BACKEND = Path(__file__).resolve().parents[1]
BUNDLE_DIR = Path(os.environ.get("BUNDLE_DIR", BACKEND / "bundles" / "s2-2026.01"))
DATA_DIR = Path(os.environ.get("DATA_DIR", BACKEND / "var"))

app = FastAPI(title="SME Credit Risk API", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
                   allow_methods=["*"], allow_headers=["*"])

KindParam = Literal["application", "behavioural"]


@lru_cache
def service() -> Service:
    return Service(BUNDLE_DIR, DATA_DIR)


@lru_cache
def auth() -> ClerkAuth:
    return ClerkAuth.from_env()


current_user, require_admin = make_dependencies(lambda: auth())


@app.get("/health", response_model=Health)
def health():
    s = service()
    return {"status": "ok", "bundle_version": s.manifest["version"], "macro_latest": str(s.macro.latest_period()),
            "macro_complete": str(s.macro.complete_period()), "auth_enabled": auth().enabled}


@app.get("/me", response_model=Me)
def me(user: User = Depends(current_user)):
    return {"id": user.id, "role": user.role, "name": user.name, "email": user.email, "auth_enabled": auth().enabled}


@app.get("/models", response_model=dict[str, ModelInfo])
def models(_: User = Depends(current_user)):
    s = service()
    return {k: {"family": b.meta["family"], "version": b.version, "metrics": b.metrics, "model_card": b.card,
                "inputs": len(b.cols)} for k, b in s.bundles.items()}


@app.get("/forms/{kind}", response_model=FormSpec)
def form(kind: KindParam, _: User = Depends(current_user)):
    return service().form_spec(kind)


@app.get("/examples/{kind}", response_model=dict[str, str | float | int | None])
def example(kind: KindParam, index: int = 0, _: User = Depends(current_user)):
    return service().example(kind, index)


@app.post("/assess/{kind}", response_model=Assessment)
def assess(kind: KindParam, req: AssessRequest, user: User = Depends(current_user)):
    try:
        hist = [m.model_dump() for m in req.repayment_history] if req.repayment_history is not None else None
        return service().assess(kind, req.inputs, hist, req.scoring_period, user=user)
    except (InputError, KeyError) as e:
        raise HTTPException(422, str(e).strip("'\""))


@app.get("/assessments", response_model=list[AssessmentSummary])
def assessments(limit: int = Query(50, ge=1, le=500), kind: KindParam | None = None, tier: str | None = None,
                q: str | None = Query(None, max_length=80), _: User = Depends(current_user)):
    return service().recent(limit, kind, tier, q)


@app.get("/assessments/{assessment_id}", response_model=Assessment)
def assessment(assessment_id: str, _: User = Depends(current_user)):
    r = service().get(assessment_id)
    if r is None:
        raise HTTPException(404, "not found")
    return r


@app.get("/stats", response_model=Stats)
def stats(_: User = Depends(current_user)):
    return service().stats()


@app.get("/macro/status", response_model=MacroStatus)
def macro_status(_: User = Depends(current_user)):
    s = service()
    return {"latest_period": str(s.macro.latest_period()), "complete_period": str(s.macro.complete_period()),
            "series": s.macro.status(), "behind_latest": s.macro.behind(s.macro.latest_period())}


@app.get("/macro/history", response_model=MacroHistory)
def macro_history(months: int = Query(36, ge=6, le=132), _: User = Depends(current_user)):
    return service().macro_history(months)


@app.post("/macro/refresh", response_model=RefreshResponse)
def macro_refresh(_: User = Depends(require_admin)):
    s, out = service(), []
    for f in (macro_mod.fetch_usd_lkr, macro_mod.fetch_rainfall):
        try:
            out.append({"ok": True, **f(s.macro)})
        except Exception as e:  # report each source separately; one failure should not block the other
            out.append({"ok": False, "source": f.__name__, "error": str(e)[:300]})
    return {"results": out, "latest_period": str(s.macro.latest_period())}


@app.put("/macro/national", response_model=Ok)
def macro_set(v: MacroValue, _: User = Depends(require_admin)):
    try:
        service().macro.set_national(v.period, v.series, v.value, v.source)
    except KeyError as e:
        raise HTTPException(422, str(e))
    return {"ok": True}
