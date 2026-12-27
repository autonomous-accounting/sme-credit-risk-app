"""Assessment service: validate inputs, build features, score, explain, record an audit entry."""
import datetime as dt
import json
import sqlite3
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from .bundles import Bundle, load_bundle
from .explain import SUGGESTED_ACTION, explain
from .features import build_frame, district_rain_features, national_macro_features, repayment_summary
from .macro import MacroStore

KINDS = ("application", "behavioural")
DERIVED = {"installment_to_revenue", "outstanding_to_loan", "months_remaining", "history_months_available"}
SUMMARY_PREFIXES = ("repayment_score", "avg_days_past_due", "missed_payments", "max_days_past_due", "days_past_due",
                    "moratorium_months", "on_moratorium")


class InputError(ValueError):
    pass


class Service:
    def __init__(self, bundle_dir: Path, data_dir: Path):
        self.bundle_dir = Path(bundle_dir)
        self.bundles: dict[str, Bundle] = {k: load_bundle(self.bundle_dir / k) for k in KINDS}
        self.manifest = json.loads((self.bundle_dir / "manifest.json").read_text())
        ref = self.bundle_dir / "reference"
        sc = json.loads((ref / "sector_categories.json").read_text())
        self.sector_category, self.category_order = sc["sector_category"], sc["category_order"]
        normals = pd.read_csv(ref / "district_rainfall_normals.csv")
        self.district_province = normals.drop_duplicates("district").set_index("district").province.to_dict()
        data_dir = Path(data_dir); data_dir.mkdir(parents=True, exist_ok=True)
        self.macro = MacroStore(data_dir / "macro.sqlite", ref)
        self.audit_db = data_dir / "audit.sqlite"
        with sqlite3.connect(self.audit_db) as c:
            c.execute("""CREATE TABLE IF NOT EXISTS assessments (id TEXT PRIMARY KEY, created_at TEXT, kind TEXT,
                         model_version TEXT, scoring_period TEXT, pd REAL, tier TEXT, inputs TEXT, result TEXT)""")

    # ------------------------------------------------------------------ reference for forms
    def form_spec(self, kind: str) -> dict:
        """Fields a banker enters. Province and sector type follow from district and sector; repayment summaries
        are computed from the monthly repayment table."""
        b = self.bundles[kind]
        fields = [f for f in b.spec["inputs"] if f["name"] not in DERIVED and f["name"] not in ("province", "sector_category")
                  and not f["name"].startswith(SUMMARY_PREFIXES)]
        inst = "proposed_installment_lkr" if kind == "application" else "monthly_installment_lkr"
        fields.append({"name": inst, "type": "number", "missing_allowed": False, "p01": 5_000.0, "median": 60_000.0, "p99": 2_000_000.0})
        return {"kind": kind, "fields": fields, "districts": self.district_province, "sectors": self.sector_category,
                "repayment_history": kind == "behavioural"}

    # ------------------------------------------------------------------ assessment
    def assess(self, kind: str, inputs: dict, repayment_history: list | None = None, period: str | None = None) -> dict:
        if kind not in KINDS:
            raise InputError(f"unknown assessment type {kind}")
        b = self.bundles[kind]
        row, warnings = self._validate(b, inputs)
        if kind == "behavioural":
            if repayment_history is not None:
                mob = int(row.get("months_since_disbursement") or 12)
                row.update(repayment_summary(repayment_history[-min(12, max(mob, 0)):] if mob < 12 else repayment_history))
            needed = [c for c in b.cols if c.startswith(SUMMARY_PREFIXES)]
            if any(c not in row for c in needed):
                raise InputError("behavioural assessment needs a repayment_history or the repayment summary fields")
        complete = self.macro.complete_period()
        scoring = pd.Period(period, "M") if period else complete
        if scoring > complete:
            missing = self.macro.behind(scoring)
            raise InputError(f"Macro data is complete only to {complete}. Enter these series for {scoring} first: "
                             + ", ".join(f"{m['label']} (last {m['last']})" for m in missing))
        nat_raw, last_real = self.macro.national_wide(scoring)
        nat = national_macro_features(nat_raw)
        X = build_frame(kind, row, scoring, nat, self.macro.rainfall(), self.category_order, b.cols)
        p = float(b.predict_pd(X)[0])
        contrib = b.contributions(X).iloc[0].to_dict()
        full_row = X.iloc[0].to_dict() | {k: v for k, v in row.items() if k not in X.columns}
        expl = explain(contrib, full_row)
        macro_status = self.macro.status(scoring)
        latest = self.macro.latest_period()
        if latest > scoring:
            warnings.append(f"Macro data is complete to {scoring}, so the model uses that month. Newer values exist for some "
                            f"series (up to {latest}) and will be used once every series is updated.")
        quarterly = [m for m in macro_status if m["months_stale"] > 0]
        if quarterly:
            warnings.append("Carried forward from their last release (published quarterly or with a lag): "
                            + ", ".join(f"{m['label']} ({m['period']})" for m in quarterly))
        rain_month = district_rain_features(self.macro.rainfall(), row["district"], scoring)["rainfall_month"]
        if rain_month is None:
            warnings.append(f"No recent rainfall data for {row['district']}; the model treated rainfall as missing.")
        elif rain_month != str(scoring):
            warnings.append(f"Rainfall for {scoring} is not published yet; used {rain_month} for {row['district']}.")
        tier = b.tier(p)
        result = {
            "id": str(uuid.uuid4()), "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "kind": kind, "model": {"name": kind, "family": b.meta["family"], "version": b.version},
            "scoring_period": str(scoring), "pd": p, "tier": tier, "suggested_action": SUGGESTED_ACTION.get(tier, ""),
            "explanation": {k: v for k, v in expl.items() if k != "all"}, "factors": expl["all"],
            "macro": macro_status, "warnings": warnings,
            "inputs": {k: _jsonable(v) for k, v in row.items()},
            "disclaimer": ("Decision aid only. Trained on a simulated Sri Lankan SME loan book with real macro data; "
                           "not validated on real bank data. PD levels lag sharp changes in the economy."),
        }
        with sqlite3.connect(self.audit_db) as c:
            c.execute("INSERT INTO assessments VALUES (?,?,?,?,?,?,?,?,?)",
                      (result["id"], result["created_at"], kind, b.version, str(scoring), p, tier,
                       json.dumps({"inputs": result["inputs"], "repayment_history": repayment_history}), json.dumps(result)))
        return result

    def _validate(self, b: Bundle, inputs: dict) -> tuple[dict, list]:
        row, warnings, errors = {}, [], []
        inputs = dict(inputs)
        if "district" in inputs and "province" not in inputs:
            inputs["province"] = self.district_province.get(inputs["district"])
        if "sme_sector" in inputs and "sector_category" not in inputs:
            inputs["sector_category"] = self.sector_category.get(inputs["sme_sector"])
        for f in b.spec["inputs"]:
            name = f["name"]
            if name in DERIVED:
                continue
            v = inputs.get(name)
            if f["type"] == "category":
                if v is None or str(v) not in f["allowed"]:
                    errors.append(f"{name}: must be one of {f['allowed'][:8]}{'...' if len(f['allowed']) > 8 else ''}")
                row[name] = None if v is None else str(v)
                continue
            if v is None or v == "":
                if f.get("missing_allowed") or name.startswith(("repayment_score_m", "months_since_restructure")):
                    row[name] = None
                    continue
                if name.startswith(SUMMARY_PREFIXES):
                    continue  # may come from repayment_history
                errors.append(f"{name}: required")
                continue
            try:
                x = float(v)
            except (TypeError, ValueError):
                errors.append(f"{name}: must be a number")
                continue
            if x < f["p01"] or x > f["p99"]:
                warnings.append(f"{name} = {x:g} is outside the range most training loans had ({f['p01']:.3g} to {f['p99']:.3g}).")
            row[name] = x
        for name in ("monthly_installment_lkr", "proposed_installment_lkr"):
            if name in inputs and inputs[name] not in (None, ""):
                row[name] = float(inputs[name])
        if errors:
            raise InputError("; ".join(errors))
        return row, warnings

    # ------------------------------------------------------------------ audit
    def get(self, assessment_id: str) -> dict | None:
        with sqlite3.connect(self.audit_db) as c:
            r = c.execute("SELECT result FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
        return json.loads(r[0]) if r else None

    def recent(self, limit: int = 50) -> list[dict]:
        with sqlite3.connect(self.audit_db) as c:
            rows = c.execute("SELECT id, created_at, kind, model_version, scoring_period, pd, tier FROM assessments "
                             "ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        keys = ["id", "created_at", "kind", "model_version", "scoring_period", "pd", "tier"]
        return [dict(zip(keys, r)) for r in rows]

    def example(self, kind: str, index: int = 0) -> dict:
        fx = json.loads((self.bundle_dir / "parity_fixture.json").read_text())[kind]
        r = dict(fx["rows"][index % len(fx["rows"])])
        r.pop(fx["period_col"], None)
        for k in ("province", "sector_category"):
            r.pop(k, None)
        return {k: v for k, v in r.items() if v is not None}


def _jsonable(v):
    if isinstance(v, (np.floating, float)):
        return None if np.isnan(v) else float(v)
    if isinstance(v, np.integer):
        return int(v)
    return v
