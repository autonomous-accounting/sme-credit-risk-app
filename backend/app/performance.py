"""What happened after the score: decision rules, outcome rules, and predicted against actual defaults."""
import datetime as dt

import pandas as pd

DECISIONS = {
    "application": ("approve", "approve_with_conditions", "refer", "decline"),
    "behavioural": ("no_action", "monitor", "contact_borrower", "restructure", "reduce_exposure"),
}
# Decisions in line with each tier's suggested action (explain.SUGGESTED_ACTION). Anything else is an override and
# needs a written reason. This table is a working assumption: a bank would replace it with its own credit policy.
IN_LINE = {
    "application": {"Low": {"approve", "approve_with_conditions"}, "Watch": {"approve_with_conditions", "refer"},
                    "High": {"approve_with_conditions", "refer", "decline"}, "Critical": {"refer", "decline"}},
    "behavioural": {"Low": {"no_action", "monitor"}, "Watch": {"monitor", "contact_borrower"},
                    "High": {"contact_borrower", "restructure", "reduce_exposure"},
                    "Critical": {"contact_borrower", "restructure", "reduce_exposure"}},
}
HORIZON_MONTHS = 12
MIN_LOANS, MIN_DEFAULTS = 100, 20  # below either, the comparison is mostly chance


def is_override(kind: str, tier: str, decision: str) -> bool:
    return decision not in IN_LINE[kind][tier.split(" ")[0]]


def defaulted_within_horizon(scoring_period: str, outcome: dict | None) -> bool | None:
    """Did the loan default (90+ days past due) within 12 months of the scoring month? None while unknown.

    A loan counts as good once seen without default at least 12 months on, once it defaults later than that, or if it
    was repaid in full. A loan never paid out has no outcome to compare.
    """
    if not outcome or outcome["status"] == "not_disbursed":
        return None
    end = pd.Period(scoring_period, "M") + HORIZON_MONTHS
    if outcome["status"] == "defaulted":
        return pd.Period(outcome["default_date"][:7], "M") <= end
    if outcome["status"] == "repaid" or pd.Period(outcome["observed_on"][:7], "M") >= end:
        return False
    return None


def check_outcome(scoring_period: str, outcome: dict, today: dt.date | None = None) -> None:
    """Raise ValueError when an outcome's dates cannot be right."""
    today = today or dt.date.today()
    start = pd.Period(scoring_period, "M").start_time.date()
    observed = dt.date.fromisoformat(outcome["observed_on"])
    if observed > today:
        raise ValueError("observed_on: cannot be in the future")
    if observed < start:
        raise ValueError(f"observed_on: cannot be before the scoring month ({scoring_period})")
    d = outcome.get("default_date")
    if outcome["status"] == "defaulted":
        if not d:
            raise ValueError("default_date: required when the loan defaulted")
        if not start <= dt.date.fromisoformat(d) <= observed:
            raise ValueError("default_date: must fall between the scoring month and the observation date")
    elif d:
        raise ValueError("default_date: only for a loan that defaulted")


def _auc(p: pd.Series, y: pd.Series) -> float | None:
    pos, neg = int(y.sum()), int((~y).sum())
    if not pos or not neg:
        return None
    return float((p.rank()[y].sum() - pos * (pos + 1) / 2) / (pos * neg))


def summarise(rows: list[dict], kind: str, tiers: list[str]) -> dict:
    rows = [r for r in rows if r["kind"] == kind]
    decided = [r["decision"] for r in rows if r["decision"]]
    df = pd.DataFrame([{"pd": r["pd"], "tier": r["tier"], "bad": b} for r in rows
                       if (b := defaulted_within_horizon(r["scoring_period"], r["outcome"])) is not None],
                      columns=["pd", "tier", "bad"])
    df["bad"] = df.bad.astype(bool)
    n, bad = len(df), int(df.bad.sum())
    return {
        "assessments": len(rows), "decided": len(decided), "overrides": sum(bool(d["override"]) for d in decided),
        "matured": n, "defaults": bad, "mean_pd": float(df.pd.mean()) if n else None, "default_rate": bad / n if n else None,
        "auc": _auc(df.pd, df.bad), "enough_data": n >= MIN_LOANS and bad >= MIN_DEFAULTS,
        "min_loans": MIN_LOANS, "min_defaults": MIN_DEFAULTS,
        "by_tier": [{"tier": t, "matured": len(g), "mean_pd": float(g.pd.mean()) if len(g) else None,
                     "default_rate": float(g.bad.mean()) if len(g) else None}
                    for t in tiers for g in [df[df.tier == t]]],
    }
