"""FastAPI entry point. Run: uvicorn app.main:app --reload (from backend/)."""
import os
from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import macro as macro_mod
from .service import InputError, Service

BACKEND = Path(__file__).resolve().parents[1]
BUNDLE_DIR = Path(os.environ.get("BUNDLE_DIR", BACKEND / "bundles" / "s2-2026.01"))
DATA_DIR = Path(os.environ.get("DATA_DIR", BACKEND / "var"))
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN")  # required for macro updates when set

app = FastAPI(title="SME Credit Risk API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
                   allow_methods=["*"], allow_headers=["*"])


@lru_cache
def service() -> Service:
    return Service(BUNDLE_DIR, DATA_DIR)


class RepaymentMonth(BaseModel):
    paid_share: float | None = Field(None, ge=0, le=1.5, description="Share of the instalment paid that month; null during a full moratorium")
    days_past_due: int = Field(0, ge=0, le=120)
    on_moratorium: bool = False


class AssessRequest(BaseModel):
    inputs: dict
    repayment_history: list[RepaymentMonth] | None = Field(None, max_length=12)
    scoring_period: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")


class MacroValue(BaseModel):
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    series: str
    value: float
    source: str = Field(min_length=3)


def admin(x_admin_token: str | None = Header(None)):
    if ADMIN_TOKEN and x_admin_token != ADMIN_TOKEN:
        raise HTTPException(403, "admin token required")


@app.get("/health")
def health():
    s = service()
    return {"status": "ok", "bundle_version": s.manifest["version"], "macro_latest": str(s.macro.latest_period()),
            "macro_complete": str(s.macro.complete_period())}


@app.get("/models")
def models():
    s = service()
    return {k: {"family": b.meta["family"], "version": b.version, "metrics": b.metrics, "model_card": b.card,
                "inputs": len(b.cols)} for k, b in s.bundles.items()}


@app.get("/forms/{kind}")
def form(kind: str):
    s = service()
    if kind not in s.bundles:
        raise HTTPException(404, "unknown form")
    return s.form_spec(kind)


@app.get("/examples/{kind}")
def example(kind: str, index: int = 0):
    return service().example(kind, index)


@app.post("/assess/{kind}")
def assess(kind: str, req: AssessRequest):
    try:
        hist = [m.model_dump() for m in req.repayment_history] if req.repayment_history is not None else None
        return service().assess(kind, req.inputs, hist, req.scoring_period)
    except InputError as e:
        raise HTTPException(422, str(e))
    except KeyError as e:
        raise HTTPException(422, str(e))


@app.get("/assessments")
def assessments(limit: int = 50):
    return service().recent(limit)


@app.get("/assessments/{assessment_id}")
def assessment(assessment_id: str):
    r = service().get(assessment_id)
    if r is None:
        raise HTTPException(404, "not found")
    return r


@app.get("/macro/status")
def macro_status():
    s = service()
    complete = s.macro.complete_period()
    return {"latest_period": str(s.macro.latest_period()), "complete_period": str(complete), "series": s.macro.status(),
            "behind_latest": s.macro.behind(s.macro.latest_period())}


@app.post("/macro/refresh", dependencies=[Depends(admin)])
def macro_refresh():
    s, out = service(), []
    for f in (macro_mod.fetch_usd_lkr, macro_mod.fetch_rainfall):
        try:
            out.append({"ok": True, **f(s.macro)})
        except Exception as e:  # report each source separately; one failure should not block the other
            out.append({"ok": False, "source": f.__name__, "error": str(e)[:300]})
    return {"results": out, "latest_period": str(s.macro.latest_period())}


@app.put("/macro/national", dependencies=[Depends(admin)])
def macro_set(v: MacroValue):
    try:
        service().macro.set_national(v.period, v.series, v.value, v.source)
    except KeyError as e:
        raise HTTPException(422, str(e))
    return {"ok": True}
