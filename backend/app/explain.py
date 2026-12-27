"""Turn exact model contributions into a banker-readable explanation.

The text is generated from fixed templates and the model's own contributions, never by a language model, so
every reason shown is one the model actually used.
"""
import math

import numpy as np

from .features import REPAYMENT_MONTHS

LABELS = {
    "business_age_years": ("Business age", "{:.1f} years"), "number_of_employees": ("Employees", "{:.0f}"),
    "annual_revenue_lkr_mn": ("Annual revenue", "Rs {:.1f} mn"), "net_profit_margin_pct": ("Net profit margin", "{:.1f}%"),
    "current_ratio": ("Current ratio", "{:.2f}"), "debt_service_coverage_ratio": ("Debt service coverage (DSCR)", "{:.2f}"),
    "debt_to_income_ratio": ("Debt to income", "{:.2f}"), "financials_age_months": ("Age of latest accounts", "{:.0f} months"),
    "existing_loans_count": ("Other loans outstanding", "{:.0f}"), "crib_score": ("CRIB score", "{:.0f}"),
    "previous_default_flag": ("Previous default on record", "{}"), "digital_payment_usage_score": ("Digital payment usage", "{:.0f}/100"),
    "loan_type": ("Loan type", "{}"), "loan_amount_lkr_mn": ("Loan amount", "Rs {:.2f} mn"), "loan_term_months": ("Loan term", "{:.0f} months"),
    "interest_rate_pct": ("Interest rate", "{:.2f}%"), "rate_type": ("Rate type", "{}"), "collateral_type": ("Collateral", "{}"),
    "collateral_value_lkr_mn": ("Collateral value", "Rs {:.2f} mn"), "loan_to_value_ratio": ("Loan to value", "{:.2f}"),
    "installment_to_revenue": ("Instalment as share of monthly revenue", "{:.1%}"), "province": ("Province", "{}"),
    "district": ("District", "{}"), "sme_sector": ("Sector", "{}"), "sector_category": ("Sector type", "{}"),
    "account_turnover_score": ("Account turnover", "{:.0f}/100"), "outstanding_balance_lkr_mn": ("Outstanding balance", "Rs {:.2f} mn"),
    "outstanding_to_loan": ("Outstanding as share of loan", "{:.0%}"), "months_since_disbursement": ("Months since disbursement", "{:.0f}"),
    "months_remaining": ("Months remaining", "{:.0f}"), "repayment_score_12m": ("Average repayment score (12m)", "{:.0f}/100"),
    "repayment_score_last_3m": ("Repayment score, last 3 months", "{:.0f}/100"),
    "repayment_score_volatility_12m": ("Repayment volatility", "{:.1f}"), "avg_days_past_due_12m": ("Average days past due (12m)", "{:.1f}"),
    "missed_payments_12m": ("Months in arrears (12m)", "{:.0f}"), "max_days_past_due_12m": ("Worst days past due (12m)", "{:.0f}"),
    "days_past_due_at_snapshot": ("Days past due now", "{:.0f}"), "moratorium_months_12m": ("Months on moratorium (12m)", "{:.0f}"),
    "on_moratorium_at_snapshot": ("On moratorium now", "{}"), "restructured_flag": ("Restructured", "{}"),
    "months_since_restructure": ("Months since restructure", "{:.0f}"), "history_months_available": ("Months of history", "{:.0f}"),
    "rainfall_z": ("District rainfall vs normal (this month)", "z = {:+.1f}"), "rainfall_z_6m": ("District rainfall vs normal (6 months)", "z = {:+.1f}"),
    "ccpi_yoy_pct": ("Inflation", "{:.1f}%"), "awpr_chg_12m": ("Change in lending rate (12m)", "{:+.1f} pts"),
    "unemployment_chg_12m": ("Change in unemployment (12m)", "{:+.1f} pts"), "power_cut_hours": ("Power cuts", "{:.1f} h/day"),
    "gdp_growth_total": ("GDP growth", "{:.1f}%"), "gdp_growth_agriculture": ("Agriculture growth", "{:.1f}%"),
    "gdp_growth_industry": ("Industry growth", "{:.1f}%"), "gdp_growth_services": ("Services growth", "{:.1f}%"),
    "private_credit_growth_pct": ("Private credit growth", "{:.1f}%"), "fx_chg_12m": ("Rupee change vs USD (12m)", "{:+.0%}"),
    "diesel_chg_12m": ("Diesel price change (12m)", "{:+.0%}"), "electricity_chg_12m": ("Electricity tariff change (12m)", "{:+.0%}"),
    "tourism_chg_12m": ("Tourist arrivals change (12m)", "{:+.0%}"), "exports_chg_12m": ("Exports change (12m)", "{:+.0%}"),
    "remittances_chg_12m": ("Remittances change (12m)", "{:+.0%}"), "ccpi_yoy_pct_lag3": ("Inflation 3 months ago", "{:.1f}%"),
    "awpr_chg_12m_lag3": ("Lending rate change, 3 months ago", "{:+.1f} pts"), "fx_chg_12m_lag3": ("Rupee change, 3 months ago", "{:+.0%}"),
    "tourism_chg_12m_lag3": ("Arrivals change, 3 months ago", "{:+.0%}"), "tourism_drawdown": ("Tourism vs recent peak", "{:+.0%}"),
    "exports_drawdown": ("Exports vs recent peak", "{:+.0%}"), "remittances_drawdown": ("Remittances vs recent peak", "{:+.0%}"),
}
DRIVER_LABELS = {"tourism_drawdown": "Tourism vs recent peak", "diesel_chg_12m": "Diesel price change",
                 "fx_chg_12m": "Rupee change vs USD", "ccpi_yoy_pct": "Inflation"}
YES_NO = {"previous_default_flag", "on_moratorium_at_snapshot", "restructured_flag"}


def group_of(col: str) -> tuple[str, str]:
    """(display key, category) for a model column."""
    if col in REPAYMENT_MONTHS:
        return "repayment_history", "Repayment behaviour"
    if "_x_" in col:
        return col.split("_x_")[0] + "_sector", "Economic conditions"
    if col.startswith(("rainfall",)):
        return col, "Weather"
    if col in LABELS and col.split("_")[0] in {"ccpi", "awpr", "unemployment", "power", "gdp", "private", "fx", "diesel",
                                               "electricity", "tourism", "exports", "remittances"}:
        return col, "Economic conditions"
    behaviour = {"account_turnover_score", "outstanding_balance_lkr_mn", "outstanding_to_loan", "months_since_disbursement",
                 "months_remaining", "repayment_score_12m", "repayment_score_last_3m", "repayment_score_volatility_12m",
                 "avg_days_past_due_12m", "missed_payments_12m", "max_days_past_due_12m", "days_past_due_at_snapshot",
                 "moratorium_months_12m", "on_moratorium_at_snapshot", "restructured_flag", "months_since_restructure",
                 "history_months_available"}
    if col in behaviour:
        return col, "Repayment behaviour"
    if col in {"province", "district", "sme_sector", "sector_category"}:
        return col, "Location and sector"
    if col in {"crib_score", "previous_default_flag", "existing_loans_count"}:
        return col, "Credit history"
    if col in {"loan_type", "loan_amount_lkr_mn", "loan_term_months", "interest_rate_pct", "rate_type", "collateral_type",
               "collateral_value_lkr_mn", "loan_to_value_ratio", "installment_to_revenue"}:
        return col, "Loan terms"
    return col, "Business and finances"


def display_value(col: str, value) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "not provided"
    if col in YES_NO:
        return "yes" if int(value) == 1 else "no"
    fmt = LABELS.get(col, (col, "{}"))[1]
    try:
        return fmt.format(value)
    except (ValueError, TypeError):
        return str(value)


def explain(contrib: dict, row: dict, top: int = 6) -> dict:
    """contrib: column -> calibrated log-odds contribution. Returns factors grouped and ranked."""
    groups: dict[str, dict] = {}
    for col, v in contrib.items():
        key, category = group_of(col)
        g = groups.setdefault(key, {"key": key, "category": category, "contribution": 0.0, "columns": []})
        g["contribution"] += float(v)
        g["columns"].append(col)
    factors = []
    for key, g in groups.items():
        if key == "repayment_history":
            scores = [row.get(c) for c in REPAYMENT_MONTHS if row.get(c) is not None and not _nan(row.get(c))]
            label, value = "Monthly repayment scores (12 months)", (f"{len(scores)} months, latest {scores[-1]:.0f}/100" if scores else "no history")
        elif key.endswith("_sector") and key[:-7] in DRIVER_LABELS:
            label, value = f"{DRIVER_LABELS[key[:-7]]}, for this sector", display_value(key[:-7], row.get(key[:-7]))
        else:
            label, value = LABELS.get(key, (key, "{}"))[0], display_value(key, row.get(key))
        c = g["contribution"]
        factors.append({"key": key, "label": label, "category": g["category"], "value": value, "contribution": round(c, 4),
                        "direction": "raises risk" if c > 0 else "lowers risk",
                        "text": f"{label} ({value}) {'raises' if c > 0 else 'lowers'} the default risk."})
    factors.sort(key=lambda f: abs(f["contribution"]), reverse=True)
    by_cat = {}
    for f in factors:
        by_cat[f["category"]] = by_cat.get(f["category"], 0.0) + f["contribution"]
    return {"risk_up": [f for f in factors if f["contribution"] > 0][:top],
            "risk_down": [f for f in factors if f["contribution"] < 0][:top],
            "by_category": [{"category": k, "contribution": round(v, 4)} for k, v in sorted(by_cat.items(), key=lambda kv: -abs(kv[1]))],
            "all": factors}


SUGGESTED_ACTION = {
    "Low (<5%)": "Risk within normal range. Standard credit review.",
    "Watch (5-15%)": "Elevated risk. Enhanced review: verify cash flow and recent accounts; consider tighter covenants or monitoring.",
    "High (15-35%)": "High risk. Refer to the credit committee; consider additional collateral, a smaller amount or a shorter term.",
    "Critical (>=35%)": "Very high risk. Decline or restructure unless strong mitigants are documented.",
}


def _nan(v):
    return isinstance(v, float) and np.isnan(v)
