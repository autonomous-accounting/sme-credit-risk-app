"""Feature pipeline: turns banker inputs plus macro data into the exact columns each model was trained on.

The macro transforms are a port of src/study2/data.py in the research repo (tag results-v2). The parity test
(tests/test_parity.py) checks that this module reproduces the research models' predictions exactly, so any
change here must keep that test passing.
"""
import math

import numpy as np
import pandas as pd

RAW_MACRO = ["ccpi_yoy_pct", "awpr_pct", "usd_lkr", "diesel_rs_l", "electricity_tariff_index", "power_cut_hours",
             "tourist_arrivals", "gdp_growth_total", "gdp_growth_agriculture", "gdp_growth_industry",
             "gdp_growth_services", "unemployment_rate", "private_credit_growth_pct", "exports_usd_mn",
             "remittances_usd_mn"]
CHANGE_SOURCES = {"usd_lkr": "fx", "diesel_rs_l": "diesel", "electricity_tariff_index": "electricity",
                  "tourist_arrivals": "tourism", "exports_usd_mn": "exports", "remittances_usd_mn": "remittances"}
INTERACTION_DRIVERS = ["tourism_drawdown", "diesel_chg_12m", "fx_chg_12m", "ccpi_yoy_pct"]
REPAYMENT_MONTHS = (["repayment_score_m01_oldest"] + [f"repayment_score_m{m:02d}" for m in range(2, 12)]
                    + ["repayment_score_m12_latest"])


def national_macro_features(m: pd.DataFrame) -> pd.DataFrame:
    """m: monthly national series indexed by pd.Period. Returns raw, change, lag, drawdown and relative forms."""
    out = m[RAW_MACRO].copy()
    out["awpr_chg_12m"] = m.awpr_pct - m.awpr_pct.shift(12)
    out["unemployment_chg_12m"] = m.unemployment_rate - m.unemployment_rate.shift(12)
    for src, name in CHANGE_SOURCES.items():
        level = m[src].clip(lower=1000) if src == "tourist_arrivals" else m[src]
        out[f"{name}_chg_12m"] = np.log(level / level.shift(12)).clip(-3, 3)
    for src, name in [("tourist_arrivals", "tourism"), ("exports_usd_mn", "exports"), ("remittances_usd_mn", "remittances")]:
        total = m[src].clip(lower=1000).rolling(12, min_periods=12).sum()
        out[f"{name}_drawdown"] = np.log(total / total.rolling(48, min_periods=1).max())
    for c in ["ccpi_yoy_pct", "awpr_chg_12m", "fx_chg_12m", "tourism_chg_12m"]:
        out[f"{c}_lag3"] = out[c].shift(3)
    for c in RAW_MACRO:
        past = m[c].shift(1).rolling(36, min_periods=12)
        out[f"{c}_rel36"] = ((m[c] - past.mean()) / past.std().replace(0, np.nan)).clip(-5, 5)
    return out


def district_rain_features(rain: pd.DataFrame, district: str, period: pd.Period, max_lag: int = 2) -> dict:
    """rain: columns period (Period), district, rain_z. Monthly z and its 6-month mean, ending at `period`.

    Rainfall for the current month is published after it ends, so live scoring uses the latest month available
    within `max_lag` months; `rainfall_month` records which month was used.
    """
    r = rain[rain.district == district].set_index("period").rain_z.sort_index()
    avail = r.loc[:period]
    if avail.empty or (period - avail.index[-1]).n > max_lag:
        return {"rainfall_z": np.nan, "rainfall_z_6m": np.nan, "rainfall_month": None}
    used = avail.index[-1]
    window = r.loc[used - 5:used]
    return {"rainfall_z": float(r[used]), "rainfall_z_6m": float(window.mean()), "rainfall_month": str(used)}


SHORTFALL_TOLERANCE = 0.05  # an instalment at least 95% paid counts as paid in full


def _month_label(i: int, n: int) -> str:
    back = n - 1 - i
    return "Latest month" if back == 0 else f"{back} month{'s' if back > 1 else ''} before"


def history_problems(history: list[dict]) -> list[str]:
    """Payment records that cannot happen, so the model has never seen them and would score them arbitrarily."""
    hist = list(history)[-12:]
    out = []
    for i, h in enumerate(hist):
        if h.get("on_moratorium"):
            continue
        dpd, share = int(h.get("days_past_due") or 0), h.get("paid_share")
        label = _month_label(i, len(hist))
        if share is not None and float(share) < 1 - SHORTFALL_TOLERANCE and dpd == 0:
            out.append(f"{label}: {round(100 * float(share))}% paid but 0 days past due. Part of the instalment is unpaid, "
                       "so it is past due: enter the days past due at month end.")
        if dpd > 30 and i > 0:
            prev = hist[i - 1]
            if not prev.get("on_moratorium") and int(prev.get("days_past_due") or 0) == 0:
                out.append(f"{label}: {dpd} days past due, but the month before shows nothing overdue. An instalment more "
                           f"than 30 days late was already overdue at the previous month end.")
    return out


def repayment_summary(history: list[dict]) -> dict:
    """history: up to 12 months, oldest first. Each month: paid_share (0-1, None during a full moratorium),
    days_past_due (int), on_moratorium (bool). Months before disbursement are simply absent.

    Reproduces the simulator's definitions: monthly score = clip(100 x paid share - 15 x instalments overdue, 0, 100).
    An instalment paid in full a few days late is not overdue at month end: up to 30 days late counts as an overdue
    instalment only when part of this or an earlier instalment is still unpaid.
    """
    hist = list(history)[-12:]
    pad = 12 - len(hist)
    scores, dpds, overdue, mor = [np.nan] * pad, [np.nan] * pad, [0] * pad, [False] * pad
    unpaid = 0.0  # share of an instalment still owed, carried from month to month
    for h in hist:
        dpd = int(h.get("days_past_due") or 0)
        share = h.get("paid_share")
        # rounded so that 95% paid (1 - 0.95 = 0.05000000000000004 in floating point) is within the tolerance
        unpaid = 0.0 if dpd == 0 else round(max(0.0, unpaid + 1 - (1 if share is None else float(share))), 6)
        k = 0 if dpd <= 30 and unpaid <= SHORTFALL_TOLERANCE else math.ceil(dpd / 30)
        scores.append(np.nan if share is None else float(np.clip(100 * float(share) - 15 * k, 0, 100)))
        dpds.append(dpd); overdue.append(k); mor.append(bool(h.get("on_moratorium")))
    s, d = np.array(scores, dtype=float), np.array(dpds, dtype=float)
    out = {name: (None if np.isnan(v) else round(float(v), 1)) for name, v in zip(REPAYMENT_MONTHS, s)}
    with np.errstate(invalid="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            out["repayment_score_12m"] = _r(np.nanmean(s))
            out["repayment_score_last_3m"] = _r(np.nanmean(s[-3:]))
            out["repayment_score_volatility_12m"] = _r(np.nanstd(s))
            out["avg_days_past_due_12m"] = _r(np.nanmean(d))
    out["missed_payments_12m"] = int(sum(k >= 1 for k in overdue))
    out["max_days_past_due_12m"] = float(max([x for x in d if not np.isnan(x)], default=0))
    out["days_past_due_at_snapshot"] = float(0 if np.isnan(d[-1]) else d[-1])
    out["moratorium_months_12m"] = int(sum(mor))
    out["on_moratorium_at_snapshot"] = int(mor[-1])
    return out


def _r(v):
    return None if v is None or np.isnan(v) else round(float(v), 1)


def engineered(row: dict, kind: str) -> dict:
    out = {}
    inst = row.get("monthly_installment_lkr") if kind == "behavioural" else row.get("proposed_installment_lkr")
    rev = row.get("annual_revenue_lkr_mn")
    out["installment_to_revenue"] = (inst / 1e6) / (rev / 12) if inst is not None and rev not in (None, 0) else np.nan
    if kind == "behavioural":
        out["outstanding_to_loan"] = row["outstanding_balance_lkr_mn"] / row["loan_amount_lkr_mn"]
        out["months_remaining"] = row["loan_term_months"] - row["months_since_disbursement"]
        out["history_months_available"] = sum(row.get(c) is not None and not _isnan(row.get(c)) for c in REPAYMENT_MONTHS)
    return out


def _isnan(v):
    return isinstance(v, float) and math.isnan(v)


def interaction_features(row: dict, sector_category: str, category_order: list[str]) -> dict:
    idx = category_order.index(sector_category) if sector_category in category_order else -1
    return {f"{d}_x_{i}": (row[d] if i == idx else 0.0) for d in INTERACTION_DRIVERS for i in range(len(category_order))}


def build_frame(kind: str, inputs: dict, period: pd.Period, nat_features: pd.DataFrame, rain: pd.DataFrame,
                category_order: list[str], cols: list[str]) -> pd.DataFrame:
    """One model-ready row in the model's column order."""
    row = dict(inputs)
    row.update(engineered(row, kind))
    if period not in nat_features.index:
        raise KeyError(f"no macro data for {period}")
    row.update(nat_features.loc[period].to_dict())
    row.update(district_rain_features(rain, row["district"], period))
    row.update(interaction_features(row, row["sector_category"], category_order))
    missing = [c for c in cols if c not in row]
    if missing:
        raise KeyError(f"missing inputs: {missing}")
    df = pd.DataFrame([{c: (np.nan if row[c] is None else row[c]) for c in cols}])
    return df
