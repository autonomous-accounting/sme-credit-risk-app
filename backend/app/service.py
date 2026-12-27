"""Assessment service: validate inputs, build features, score, explain, record an audit entry."""
import datetime as dt
import json
import sqlite3
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from .auth import User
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
            have = {r[1] for r in c.execute("PRAGMA table_info(assessments)")}
            for col in ("sector", "district", "user_id", "user_name"):
                if col not in have:
                    c.execute(f"ALTER TABLE assessments ADD COLUMN {col} TEXT")
            if "sector" not in have:  # rows written before the column existed: fill from the stored inputs
                c.execute("""UPDATE assessments SET sector = json_extract(inputs, '$.inputs.sme_sector'),
                             district = json_extract(inputs, '$.inputs.district') WHERE sector IS NULL""")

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
    def assess(self, kind: str, inputs: dict, repayment_history: list | None = None, period: str | None = None,
               user: User | None = None) -> dict:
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
        now = pd.Period(dt.date.today(), "M")
        scoring = pd.Period(period, "M") if period else self.macro.scoring_default()
        if scoring > now:
            raise InputError(f"Cannot score {scoring}: it is in the future (latest allowed month is {now}).")
        nat_raw, last_real = self.macro.national_wide(scoring)
        nat = national_macro_features(nat_raw)
        X = build_frame(kind, row, scoring, nat, self.macro.rainfall(), self.category_order, b.cols)
        p = float(b.predict_pd(X)[0])
        contrib_df, base = b.explain(X)
        contrib = contrib_df.iloc[0].to_dict()
        full_row = X.iloc[0].to_dict() | {k: v for k, v in row.items() if k not in X.columns}
        expl = explain(contrib, full_row)
        macro_status = self.macro.status(scoring)
        est = [m for m in macro_status if m["estimated"]]
        if est:
            warnings.append(f"Not yet published for {scoring}, so estimated: "
                            + "; ".join(f"{m['label']} ({m['estimate_method']} from {m['period']})" for m in est)
                            + ". An analyst can replace any estimate with the official figure on the Economic data page.")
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
            "base_log_odds": float(base[0]),
            "macro": macro_status, "warnings": warnings,
            "inputs": {k: _jsonable(v) for k, v in row.items()},
            "assessed_by": {"id": user.id, "name": user.name or user.email} if user else None,
            "disclaimer": ("Decision aid only. Trained on a simulated Sri Lankan SME loan book with real macro data; "
                           "not validated on real bank data. PD levels lag sharp changes in the economy."),
        }
        with sqlite3.connect(self.audit_db) as c:
            c.execute("INSERT INTO assessments (id, created_at, kind, model_version, scoring_period, pd, tier, inputs, result, "
                      "sector, district, user_id, user_name) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (result["id"], result["created_at"], kind, b.version, str(scoring), p, tier,
                       json.dumps({"inputs": result["inputs"], "repayment_history": repayment_history}), json.dumps(result),
                       row.get("sme_sector"), row.get("district"), user.id if user else None,
                       (user.name or user.email) if user else None))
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
        if not r:
            return None
        res = json.loads(r[0])
        for m in res.get("macro", []):  # saved before estimates were tracked: lagging values were carried forward
            m.setdefault("published_value", m["value"])
            m.setdefault("origin", "seed" if m.get("source", "").startswith("Research reference") else "manual")
            m.setdefault("estimated", m.get("months_stale", 0) > 0)
            m.setdefault("estimate_method", "carried forward" if m["estimated"] else None)
        return res

    def recent(self, limit: int = 50, kind: str | None = None, tier: str | None = None, q: str | None = None) -> list[dict]:
        sql = ("SELECT id, created_at, kind, model_version, scoring_period, pd, tier, sector, district, user_name "
               "FROM assessments WHERE 1=1")
        args: list = []
        if kind:
            sql += " AND kind = ?"; args.append(kind)
        if tier:
            sql += " AND tier = ?"; args.append(tier)
        if q:
            sql += " AND (id LIKE ? OR sector LIKE ? OR district LIKE ? OR user_name LIKE ?)"; args += [f"%{q}%"] * 4
        sql += " ORDER BY created_at DESC, rowid DESC LIMIT ?"; args.append(int(limit))
        with sqlite3.connect(self.audit_db) as c:
            rows = c.execute(sql, args).fetchall()
        keys = ["id", "created_at", "kind", "model_version", "scoring_period", "pd", "tier", "sector", "district", "assessed_by"]
        return [dict(zip(keys, r)) for r in rows]

    def stats(self, days: int = 30) -> dict:
        with sqlite3.connect(self.audit_db) as c:
            df = pd.read_sql("SELECT created_at, kind, pd, tier FROM assessments", c)
        tiers = list(self.bundles["behavioural"].meta["risk_tier_labels"])
        by_tier = [{"tier": t, "count": int((df.tier == t).sum())} for t in tiers]
        today = dt.datetime.now(dt.timezone.utc).date()
        span = pd.date_range(today - dt.timedelta(days=days - 1), today, freq="D")
        df["date"] = pd.to_datetime(df.created_at, utc=True).dt.date
        g = df.groupby("date").agg(count=("pd", "size"), mean_pd=("pd", "mean"))
        daily = [{"date": d.date().isoformat(), "count": int(g["count"].get(d.date(), 0)),
                  "mean_pd": float(g["mean_pd"].get(d.date(), 0.0))} for d in span]
        return {"total": int(len(df)), "by_kind": {k: int((df.kind == k).sum()) for k in KINDS}, "by_tier": by_tier,
                "mean_pd": float(df.pd.mean()) if len(df) else None, "last_30_days": daily}

    def macro_history(self, months: int = 36) -> dict:
        until = self.macro.latest_period()
        w, _ = self.macro.national_wide(until)
        long = self.macro.national_long()
        w = w.iloc[-months:]
        out = {}
        for s in w.columns:
            real = set(long.loc[long.series == s, "period"])
            out[s] = [float(v) if str(p) in real and pd.notna(v) else None for p, v in w[s].items()]
        return {"periods": [str(p) for p in w.index], "series": out}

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
