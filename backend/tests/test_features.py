import math

import numpy as np
import pytest

from app.features import repayment_summary


def test_repayment_summary_follows_the_simulator_definitions():
    hist = [{"paid_share": 1.0, "days_past_due": 0}] * 9 + [
        {"paid_share": 0.5, "days_past_due": 20}, {"paid_share": None, "days_past_due": 0, "on_moratorium": True},
        {"paid_share": 0.0, "days_past_due": 45}]
    s = repayment_summary(hist)
    assert s["repayment_score_m01_oldest"] == 100.0
    assert s["repayment_score_m10"] == 35.0                  # 100 x 0.5 - 15 x 1 instalment overdue
    assert s["repayment_score_m11"] is None                  # full moratorium month has no score
    assert s["repayment_score_m12_latest"] == 0.0            # clipped at 0
    assert s["missed_payments_12m"] == 2 and s["max_days_past_due_12m"] == 45 and s["days_past_due_at_snapshot"] == 45
    assert s["moratorium_months_12m"] == 1 and s["on_moratorium_at_snapshot"] == 0
    scores = [100.0] * 9 + [35.0, 0.0]
    assert s["repayment_score_12m"] == round(float(np.mean(scores)), 1)


def test_young_loans_have_blank_early_months():
    s = repayment_summary([{"paid_share": 1.0, "days_past_due": 0}] * 4)
    assert s["repayment_score_m01_oldest"] is None and s["repayment_score_m08"] is None
    assert s["repayment_score_m09"] == 100.0 and s["avg_days_past_due_12m"] == 0.0


def test_rainfall_uses_the_latest_published_month_within_two_months():
    import pandas as pd
    from app.features import district_rain_features
    rain = pd.DataFrame({"period": pd.PeriodIndex(["2026-08", "2026-09", "2026-10"], freq="M"),
                         "district": "Galle", "rain_z": [0.5, 1.0, 2.0]})
    r = district_rain_features(rain, "Galle", pd.Period("2026-12", "M"))
    assert r["rainfall_month"] == "2026-10" and r["rainfall_z"] == 2.0 and r["rainfall_z_6m"] == pytest.approx(3.5 / 3)
    assert math.isnan(district_rain_features(rain, "Galle", pd.Period("2027-02", "M"))["rainfall_z"])


def test_paying_in_full_a_few_days_late_is_not_a_missed_instalment():
    full = {"paid_share": 1.0, "days_past_due": 0}
    s = repayment_summary([full] * 11 + [{"paid_share": 1.0, "days_past_due": 10}])
    assert s["repayment_score_m12_latest"] == 100.0 and s["missed_payments_12m"] == 0 and s["days_past_due_at_snapshot"] == 10
    # still owing part of an earlier instalment: overdue even though this month was paid in full
    s = repayment_summary([full] * 10 + [{"paid_share": 0.5, "days_past_due": 20}, {"paid_share": 1.0, "days_past_due": 20}])
    assert s["missed_payments_12m"] == 2 and s["repayment_score_m12_latest"] == 85.0


def test_ninety_five_percent_paid_counts_as_paid_in_full():
    full = {"paid_share": 1.0, "days_past_due": 0}
    s = repayment_summary([full] * 11 + [{"paid_share": 0.95, "days_past_due": 10}])
    assert s["missed_payments_12m"] == 0 and s["repayment_score_m12_latest"] == 95.0
    s = repayment_summary([full] * 11 + [{"paid_share": 0.94, "days_past_due": 10}])
    assert s["missed_payments_12m"] == 1


def test_impossible_payment_records_are_reported():
    from app.features import history_problems
    full = {"paid_share": 1.0, "days_past_due": 0}
    assert history_problems([full] * 12) == []
    assert history_problems([full] * 11 + [{"paid_share": 0.96, "days_past_due": 0}]) == []  # within the tolerance
    p = history_problems([full] * 11 + [{"paid_share": 0.5, "days_past_due": 0}])
    assert len(p) == 1 and p[0].startswith("Latest month: 50% paid but 0 days past due")
    p = history_problems([full] * 11 + [{"paid_share": 1.0, "days_past_due": 35}])
    assert len(p) == 1 and "the month before shows nothing overdue" in p[0]
    ok = [full] * 9 + [{"paid_share": 0.6, "days_past_due": 15}, {"paid_share": 0.3, "days_past_due": 45},
                       {"paid_share": 0.0, "days_past_due": 75}]
    assert history_problems(ok) == []
    mor = [full] * 10 + [{"paid_share": None, "days_past_due": 0, "on_moratorium": True},
                         {"paid_share": 0.5, "days_past_due": 0, "on_moratorium": True}]
    assert history_problems(mor) == []  # interest-only months under a moratorium are not overdue
