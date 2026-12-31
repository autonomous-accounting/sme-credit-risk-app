"""FastAPI entry point. Run: uvicorn app.main:app --reload (from backend/)."""
import datetime as dt
import logging
import os
import threading
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from . import macro as macro_mod
from .auth import ClerkAuth, User, make_dependencies
from .schemas import (AssessRequest, Assessment, AssessmentSummary, DecisionRequest, FormSpec, Health, MacroHistory, MacroStatus, MacroValue,
                      Me, ModelInfo, Ok, OutcomeRequest, Performance, RefreshResponse, Stats)
from .service import InputError, Service

BACKEND = Path(__file__).resolve().parents[1]
BUNDLE_DIR = Path(os.environ.get("BUNDLE_DIR", BACKEND / "bundles" / "s2-2026.02"))
DATA_DIR = Path(os.environ.get("DATA_DIR", BACKEND / "var"))

log = logging.getLogger("sme-credit-risk")
_refresh_lock = threading.Lock()
_last_refresh: dict | None = None


def run_refresh(automatic: bool = False) -> dict:
    """Fetch every public source once. Serialised so a manual refresh never overlaps the automatic one."""
    global _last_refresh
    with _refresh_lock:
        s = service()
        results = macro_mod.refresh_all(s.macro)
        _last_refresh = {"results": results, "latest_period": str(s.macro.latest_period()),
                         "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "automatic": automatic}
    return _last_refresh


def _refresh_loop(hours: float, stop: threading.Event):
    while not stop.is_set():
        try:
            r = run_refresh(automatic=True)
            failed = [x.get("series") for x in r["results"] if not x["ok"]]
            log.info("macro refresh done; failed: %s", failed or "none")
        except Exception:  # keep the loop alive; the next run may succeed
            log.exception("macro refresh failed")
        stop.wait(hours * 3600)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Check the configuration before serving, then refresh public macro data on start-up and every
    MACRO_REFRESH_HOURS (default 12; 0 turns it off)."""
    auth(); service()  # a bad production configuration stops the server here, not on the first request
    hours = float(os.environ.get("MACRO_REFRESH_HOURS", "12"))
    stop = threading.Event()
    if hours > 0:
        threading.Thread(target=_refresh_loop, args=(hours, stop), daemon=True, name="macro-refresh").start()
    yield
    stop.set()


app = FastAPI(title="SME Credit Risk API", version="0.4.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
                   allow_methods=["*"], allow_headers=["*"])

KindParam = Literal["application", "behavioural"]


@lru_cache
def service() -> Service:
    url = os.environ.get("DATABASE_URL")
    if os.environ.get("APP_ENV") == "production" and not url:
        raise RuntimeError("APP_ENV=production requires DATABASE_URL (PostgreSQL) for the audit store")
    return Service(BUNDLE_DIR, DATA_DIR, url)


@lru_cache
def auth() -> ClerkAuth:
    return ClerkAuth.from_env()


current_user, require_admin, require_manager = make_dependencies(lambda: auth())


@app.get("/health", response_model=Health)
def health():
    s = service()
    at = s.macro.scoring_default()
    return {"status": "ok", "bundle_version": s.manifest["version"], "macro_latest": str(s.macro.latest_period()),
            "macro_complete": str(s.macro.complete_period()), "scoring_period": str(at),
            "estimated_count": len(s.macro.estimated(at)), "auth_enabled": auth().enabled}


@app.get("/me", response_model=Me)
def me(user: User = Depends(current_user)):
    return {"id": user.id, "role": user.role, "name": user.name, "email": user.email, "branch": user.branch,
            "auth_enabled": auth().enabled}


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
        return service().assess(kind, req.inputs, hist, req.scoring_period, user=user, loan_ref=req.loan_ref)
    except (InputError, KeyError) as e:
        raise HTTPException(422, str(e).strip("'\""))


@app.get("/assessments", response_model=list[AssessmentSummary])
def assessments(limit: int = Query(50, ge=1, le=500), kind: KindParam | None = None, tier: str | None = None,
                q: str | None = Query(None, max_length=80), user: User = Depends(current_user)):
    return service().recent(limit, kind, tier, q, user)


@app.get("/assessments/{assessment_id}", response_model=Assessment)
def assessment(assessment_id: str, user: User = Depends(current_user)):
    return _found(service().get(assessment_id, user))


@app.post("/assessments/{assessment_id}/decision", response_model=Assessment)
def record_decision(assessment_id: str, req: DecisionRequest, user: User = Depends(current_user)):
    try:
        return _found(service().record_decision(assessment_id, req.decision, req.reason, user))
    except InputError as e:
        raise HTTPException(422, str(e))


@app.post("/assessments/{assessment_id}/outcome", response_model=Assessment)
def record_outcome(assessment_id: str, req: OutcomeRequest, user: User = Depends(require_manager)):
    try:
        return _found(service().record_outcome(assessment_id, req.model_dump(mode="json"), user))
    except InputError as e:
        raise HTTPException(422, str(e))


def _found(r: dict | None) -> dict:
    if r is None:  # also the answer when it exists but this user may not see it
        raise HTTPException(404, "not found")
    return r


@app.get("/performance", response_model=dict[str, Performance])
def performance(user: User = Depends(require_manager)):
    """Predicted against actual defaults, for assessments whose 12-month outcome is known."""
    return service().performance(user)


@app.get("/stats", response_model=Stats)
def stats(user: User = Depends(current_user)):
    return service().stats(user=user)


@app.get("/macro/status", response_model=MacroStatus)
def macro_status(_: User = Depends(current_user)):
    s = service()
    at = s.macro.scoring_default()
    return {"latest_period": str(s.macro.latest_period()), "complete_period": str(s.macro.complete_period()),
            "scoring_period": str(at), "series": s.macro.status(at), "behind_latest": s.macro.behind(s.macro.latest_period()),
            "estimated": s.macro.estimated(at), "last_refresh": _last_refresh}


@app.get("/macro/history", response_model=MacroHistory)
def macro_history(months: int = Query(36, ge=6, le=132), _: User = Depends(current_user)):
    return service().macro_history(months)


@app.post("/macro/refresh", response_model=RefreshResponse)
def macro_refresh(_: User = Depends(require_admin)):
    return run_refresh()


@app.put("/macro/national", response_model=Ok)
def macro_set(v: MacroValue, _: User = Depends(require_admin)):
    try:
        service().macro.set_national(v.period, v.series, v.value, v.source)
    except (KeyError, ValueError) as e:
        raise HTTPException(422, str(e))
    return {"ok": True}
