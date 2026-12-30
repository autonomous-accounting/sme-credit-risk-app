"""Bad inputs must be refused with a message that names the field: never a crash, never a score."""
import pytest


@pytest.fixture(scope="module")
def example(client):
    return {k: client.get(f"/examples/{k}").json() for k in ("application", "behavioural")}


def assess(client, kind, inputs, **body):
    return client.post(f"/assess/{kind}", json={"loan_ref": "SME-2026-001", "inputs": inputs, **body})


INSTALMENT = {"application": "proposed_installment_lkr", "behavioural": "monthly_installment_lkr"}


@pytest.mark.parametrize("kind", ["application", "behavioural"])
@pytest.mark.parametrize("bad", ["abc", "nan", "inf", -60000, 0, "", None])
def test_bad_instalment_is_refused(client, example, kind, bad):
    r = assess(client, kind, {**example[kind], INSTALMENT[kind]: bad})
    assert r.status_code == 422 and INSTALMENT[kind] in r.json()["detail"]


@pytest.mark.parametrize("kind", ["application", "behavioural"])
def test_missing_instalment_is_refused(client, example, kind):
    inputs = {k: v for k, v in example[kind].items() if k != INSTALMENT[kind]}
    r = assess(client, kind, inputs)
    assert r.status_code == 422 and INSTALMENT[kind] in r.json()["detail"]


@pytest.mark.parametrize("field,bad", [("loan_amount_lkr_mn", 0), ("annual_revenue_lkr_mn", -5), ("loan_term_months", 0),
                                       ("crib_score", "nan"), ("number_of_employees", -1)])
@pytest.mark.parametrize("kind", ["application", "behavioural"])
def test_impossible_numbers_are_refused(client, example, kind, field, bad):
    r = assess(client, kind, {**example[kind], field: bad})
    assert r.status_code == 422 and field in r.json()["detail"]


def test_a_loss_making_business_can_still_be_assessed(client, example):
    r = assess(client, "application", {**example["application"], "net_profit_margin_pct": -4, "debt_service_coverage_ratio": -0.5})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("period", ["2026-13", "2026-00", "garbage", "1990-01"])
def test_impossible_month_is_refused(client, example, period):
    assert assess(client, "application", example["application"], scoring_period=period).status_code == 422
    if period != "1990-01":
        body = {"period": period, "series": "usd_lkr", "value": 300, "source": "test"}
        assert client.put("/macro/national", json=body).status_code == 422


@pytest.mark.parametrize("ref", [None, "", "ab", "Nimal Perera", "853400937V", "198534000937"])
def test_loan_reference_is_required_and_cannot_be_a_name_or_nic(client, example, ref):
    r = client.post("/assess/application", json={"loan_ref": ref, "inputs": example["application"]})
    assert r.status_code == 422 and r.json()["detail"][0]["loc"][-1] == "loan_ref"
