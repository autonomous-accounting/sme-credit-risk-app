"""The app must reproduce the research models' predictions exactly from raw inputs plus stored macro data."""
import json

import numpy as np
import pytest

from conftest import BACKEND

FIXTURE = json.loads((BACKEND / "bundles" / "s2-2026.02" / "parity_fixture.json").read_text())


@pytest.mark.parametrize("kind", ["behavioural", "application"])
def test_app_reproduces_research_pd(svc, kind):
    fx = FIXTURE[kind]
    got = []
    for row in fx["rows"]:
        row = dict(row)
        period = row.pop(fx["period_col"])
        got.append(svc.assess(kind, row, None, period)["pd"])
    np.testing.assert_allclose(got, fx["pd"], rtol=1e-6, atol=1e-9)


@pytest.mark.parametrize("kind", ["behavioural", "application"])
def test_contributions_add_up_to_the_calibrated_log_odds(svc, kind):
    import pandas as pd
    from app.features import build_frame, national_macro_features
    fx = FIXTURE[kind]
    row = dict(fx["rows"][0]); period = pd.Period(row.pop(fx["period_col"]), "M")
    b = svc.bundles[kind]
    nat_raw, _ = svc.macro.national_wide(period)
    inputs, _ = svc._validate(b, row)
    inputs |= {k: v for k, v in row.items() if k not in inputs}
    X = build_frame(kind, inputs, period, national_macro_features(nat_raw), svc.macro.rainfall(), svc.category_order, b.cols)
    contrib, base = b.explain(X)
    p = b.predict_pd(X)[0]
    assert float(contrib.iloc[0].sum() + base[0]) == pytest.approx(np.log(p / (1 - p)), abs=1e-4)
