"""Convert Study 2 research bundles into portable app bundles.

Run with the research environment, from this repo's root:

    python scripts/convert_bundle.py --research-repo ../SME-credit-risk-predictor \\
        --bundles bundles_s2-2026.02 --snapshots study2_delays

The research bundles pickle the research wrapper class (src.study2.models.Study2Model). The app must not
depend on research code, so this script unwraps each model into plain library objects:

  behavioural  XGBoost, plain or monotone: a scikit-learn Pipeline (ColumnTransformer -> XGBClassifier)
  application  LightGBM: an LGBMClassifier plus the category levels it was trained with

and stores the Platt calibrator as two numbers. It also writes reference tables the app needs (district
coordinates and rainfall normals, sector categories, national macro history) and a parity fixture: raw
input rows with the research model's PD, which the app's tests must reproduce.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

APP_ROOT = Path(__file__).resolve().parents[1]


def calibrator_coefficients(cal):
    lr = cal.lr_
    return {"slope": float(lr.coef_[0][0]), "intercept": float(lr.intercept_[0])}


def convert(research: Path, out_root: Path, bundles: str = "bundles", snapshots: str = "study2", n_fixture: int = 40):
    sys.path.insert(0, str(research))
    from simulator import config as C
    from src.study2 import data as D
    from src.study2 import models as M

    src = research / "models" / "study2" / bundles
    manifest = json.loads((src / "manifest.json").read_text())
    version = manifest["version"]
    out = out_root / version
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    fixtures = {}
    for name in ("behavioural", "application"):
        b = joblib.load(src / name / "model.joblib")
        m, cal = b["model"], b["calibrator"]
        d = out / name
        d.mkdir()
        meta = {"name": name, "version": version, "family": m.family, "cols": m.cols, "macro_cols": b["macro_cols"],
                "calibration": calibrator_coefficients(cal), "risk_tier_bins": [float(x) for x in b["risk_tier_bins"]],
                "risk_tier_labels": b["risk_tier_labels"],
                "categorical": [c for c in m.cols if c in D.CATEGORICAL]}
        if m.family in ("XGBoost", "Monotone XGBoost"):
            meta["encoding"] = "pipeline"
            joblib.dump(m.model_, d / "estimator.joblib")
        elif m.family in ("LightGBM", "Monotone LightGBM"):
            meta["encoding"] = "native"
            meta["categories"] = {c: [str(v) for v in cats] for c, cats in m.categories_.items()}
            joblib.dump(m.model_, d / "estimator.joblib")
        else:
            raise NotImplementedError(m.family)
        (d / "meta.json").write_text(json.dumps(meta, indent=2))
        for f in ("feature_spec.json", "metrics.json", "MODEL_CARD.md"):
            shutil.copy(src / name / f, d / f)

        # Parity fixture: raw rows (before engineered and macro features) and the research PD.
        frame = D.load_snapshots(research / "data" / "raw" / snapshots) if name == "behavioural" else D.load_applications()
        period_col = "observation_period" if name == "behavioural" else "application_period"
        rows = frame[frame.year == 2024].sample(n_fixture, random_state=7).reset_index(drop=True)
        pd_research = cal.transform(M.predict_pd(m, rows))
        raw_cols = [c for c in frame.columns if c in RAW_INPUTS[name]] + [period_col]
        fixtures[name] = {"period_col": period_col, "rows": json.loads(rows[raw_cols].to_json(orient="records")),
                          "pd": pd_research.tolist()}
        print(f"{name}: {m.family}, {len(m.cols)} inputs")

    ref = out / "reference"
    ref.mkdir()
    shutil.copy(research / "data" / "raw" / "study2" / "macro_national_monthly.csv", ref / "macro_national_monthly.csv")
    rain = pd.read_csv(research / "simulator" / "reference" / "rainfall_monthly.csv")
    rain["month"] = rain.period.str[5:7].astype(int)
    ok = rain.rain_z.abs() > 0.05
    sd = ((rain.rain_mm - rain.normal_1991_2020_mm) / rain.rain_z)[ok].groupby([rain.district, rain.month]).median()
    normals = rain.groupby(["district", "month"]).normal_1991_2020_mm.first().to_frame("normal_mm")
    normals["sd_mm"] = sd
    prof = pd.read_csv(research / "simulator" / "reference" / "district_profiles.csv")[["district", "province", "lat", "lon"]]
    normals.reset_index().merge(prof, on="district").to_csv(ref / "district_rainfall_normals.csv", index=False)
    rain[["period", "district", "rain_mm", "rain_z"]].to_csv(ref / "district_rainfall_history.csv", index=False)
    (ref / "sector_categories.json").write_text(json.dumps({"sector_category": C.SECTOR_CATEGORY,
                                                             "category_order": D.SECTOR_CATEGORIES}, indent=2))
    (out / "parity_fixture.json").write_text(json.dumps(fixtures))
    (out / "manifest.json").write_text(json.dumps({**manifest, "converted_from": f"research repo models/study2/{bundles}"}, indent=2))
    print("wrote", out)


# Inputs a bank system or banker supplies. Engineered and macro features are computed by the app.
REPAYMENT = (["repayment_score_m01_oldest"] + [f"repayment_score_m{m:02d}" for m in range(2, 12)] + ["repayment_score_m12_latest"])
BASE = ["province", "district", "sme_sector", "sector_category", "business_age_years", "number_of_employees",
        "annual_revenue_lkr_mn", "net_profit_margin_pct", "current_ratio", "debt_service_coverage_ratio",
        "debt_to_income_ratio", "financials_age_months", "existing_loans_count", "crib_score", "previous_default_flag",
        "digital_payment_usage_score", "loan_type", "loan_amount_lkr_mn", "loan_term_months", "interest_rate_pct",
        "rate_type", "collateral_type", "collateral_value_lkr_mn", "loan_to_value_ratio"]
RAW_INPUTS = {
    "application": BASE + ["proposed_installment_lkr"],
    "behavioural": BASE + ["monthly_installment_lkr", "account_turnover_score", "outstanding_balance_lkr_mn",
                           "months_since_disbursement", *REPAYMENT, "repayment_score_12m", "repayment_score_last_3m",
                           "repayment_score_volatility_12m", "avg_days_past_due_12m", "missed_payments_12m",
                           "max_days_past_due_12m", "days_past_due_at_snapshot", "moratorium_months_12m",
                           "on_moratorium_at_snapshot", "restructured_flag", "months_since_restructure"],
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--research-repo", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=APP_ROOT / "backend" / "bundles")
    ap.add_argument("--bundles", default="bundles", help="folder under models/study2/ in the research repo")
    ap.add_argument("--snapshots", default="study2", help="dataset folder under data/raw/ used for the parity fixture")
    a = ap.parse_args()
    convert(a.research_repo.resolve(), a.out, a.bundles, a.snapshots)
