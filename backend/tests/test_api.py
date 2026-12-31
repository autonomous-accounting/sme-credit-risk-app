import datetime as dt

import pandas as pd

def test_health_and_models(client):
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["bundle_version"] == "s2-2026.04"
    m = client.get("/models").json()
    assert m["behavioural"]["family"] == "Monotone XGBoost" and m["application"]["family"] == "LightGBM"


def test_assess_example_application_returns_pd_tier_and_reasons(client):
    ex = client.get("/examples/application").json()
    r = client.post("/assess/application", json={"loan_ref": "SME-TEST-1", "inputs": ex, "scoring_period": "2025-06"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert 0 < j["pd"] < 1 and j["tier"] and j["suggested_action"]
    assert j["explanation"]["risk_up"] or j["explanation"]["risk_down"]
    assert client.get(f"/assessments/{j['id']}").json()["pd"] == j["pd"]


def test_behavioural_assessment_from_monthly_history(client):
    ex = client.get("/examples/behavioural").json()
    for k in list(ex):
        if k.startswith(("repayment_score", "avg_days", "missed", "max_days", "days_past", "moratorium", "on_moratorium")):
            ex.pop(k)
    good = [{"paid_share": 1.0, "days_past_due": 0}] * 12
    bad = [{"paid_share": 1.0, "days_past_due": 0}] * 8 + [{"paid_share": 0.4, "days_past_due": 25},
           {"paid_share": 0.3, "days_past_due": 50}, {"paid_share": 0.2, "days_past_due": 75}, {"paid_share": 0.0, "days_past_due": 85}]
    p_good = client.post("/assess/behavioural", json={"loan_ref": "SME-TEST-1", "inputs": ex, "repayment_history": good, "scoring_period": "2025-06"}).json()["pd"]
    p_bad = client.post("/assess/behavioural", json={"loan_ref": "SME-TEST-1", "inputs": ex, "repayment_history": bad, "scoring_period": "2025-06"}).json()["pd"]
    assert p_bad > 3 * p_good


def test_invalid_inputs_are_rejected_with_reasons(client):
    r = client.post("/assess/application", json={"loan_ref": "SME-TEST-1", "inputs": {"district": "Atlantis"}})
    assert r.status_code == 422 and "district" in r.json()["detail"]


def test_manual_macro_entry_is_recorded_with_source(client):
    r = client.put("/macro/national", json={"period": "2026-01", "series": "ccpi_yoy_pct", "value": 2.4, "source": "CBSL press release (test)"})
    assert r.status_code == 200
    s = client.get("/macro/status").json()
    assert s["latest_period"] == "2026-01"
    ccpi = next(x for x in s["series"] if x["series"] == "ccpi_yoy_pct")
    assert ccpi["value"] == 2.4 and ccpi["source"].startswith("CBSL")
    awpr = next(x for x in s["series"] if x["series"] == "awpr_pct")
    assert awpr["period"] == "2025-12" and awpr["months_stale"] == 1


def test_scoring_estimates_unpublished_series_and_flags_them(client):
    ex = client.get("/examples/application").json()
    client.put("/macro/national", json={"period": "2026-02", "series": "usd_lkr", "value": 300.0, "source": "test"})
    h = client.get("/health").json()
    assert h["macro_complete"] == "2025-12" and h["scoring_period"] == "2026-02" and h["estimated_count"] > 0
    r = client.post("/assess/application", json={"loan_ref": "SME-TEST-1", "inputs": ex}).json()
    assert r["scoring_period"] == "2026-02"
    assert any("so estimated" in w and "Lending rate (AWPR, %) (carried forward from 2025-12)" in w for w in r["warnings"])
    awpr = next(m for m in r["macro"] if m["series"] == "awpr_pct")
    assert awpr["estimated"] and awpr["estimate_method"] == "carried forward"
    fx = next(m for m in r["macro"] if m["series"] == "usd_lkr")
    assert not fx["estimated"] and fx["value"] == 300.0
    nxt = str(pd.Period(dt.date.today(), "M") + 1)
    bad = client.post("/assess/application", json={"loan_ref": "SME-TEST-1", "inputs": ex, "scoring_period": nxt})
    assert bad.status_code == 422 and "future" in bad.json()["detail"]


def test_refresh_reports_each_source(client, monkeypatch):
    from app import macro, main
    monkeypatch.setattr(macro, "refresh_all", lambda store: [
        {"ok": True, "series": "ccpi_yoy_pct", "source": "IMF", "months": "nothing new", "values_written": 0},
        {"ok": False, "series": "diesel_rs_l", "source": "CPC", "error": "timeout"}])
    r = client.post("/macro/refresh").json()
    assert [x["ok"] for x in r["results"]] == [True, False] and r["at"] and r["automatic"] is False
    s = client.get("/macro/status").json()
    assert s["last_refresh"]["results"][1]["error"] == "timeout"
    assert {"scoring_period", "estimated"} <= set(s)


def test_response_shapes_for_the_frontend(client):
    """Every route the frontend calls returns its declared schema (FastAPI validates response_model)."""
    assert client.get("/me").json()["auth_enabled"] is False
    st = client.get("/stats").json()
    assert {"total", "by_kind", "by_tier", "mean_pd", "last_30_days"} <= st.keys() and len(st["last_30_days"]) == 30
    h = client.get("/macro/history?months=24").json()
    assert len(h["periods"]) == 24 and "usd_lkr" in h["series"] and len(h["series"]["usd_lkr"]) == 24
    ex = client.get("/examples/behavioural?index=3").json()
    r = client.post("/assess/behavioural", json={"loan_ref": "SME-TEST-1", "inputs": ex}).json()
    assert abs(sum(f["contribution"] for f in r["factors"]) + r["base_log_odds"]
               - __import__("math").log(r["pd"] / (1 - r["pd"]))) < 1e-3
    rows = client.get("/assessments", params={"kind": "behavioural", "q": ex["district"][:4]}).json()
    assert rows and all(x["kind"] == "behavioural" for x in rows) and rows[0]["district"] == ex["district"]
    assert client.get("/forms/nonsense").status_code == 422


def test_old_audit_rows_get_sector_and_district(tmp_path):
    """Audit databases created before the sector/district columns are migrated and back-filled."""
    import json
    import sqlite3
    from app.service import Service
    from conftest import BACKEND
    with sqlite3.connect(tmp_path / "audit.sqlite") as c:
        c.execute("""CREATE TABLE assessments (id TEXT PRIMARY KEY, created_at TEXT, kind TEXT, model_version TEXT,
                     scoring_period TEXT, pd REAL, tier TEXT, inputs TEXT, result TEXT)""")
        c.execute("INSERT INTO assessments VALUES ('old1', '2026-01-01T00:00:00+00:00', 'application', 'v', '2025-12', 0.1, "
                  "'Watch (5-15%)', ?, '{}')", (json.dumps({"inputs": {"sme_sector": "Tourism and Hospitality", "district": "Galle"}}),))
    rows = Service(BACKEND / "bundles" / "s2-2026.04", tmp_path).recent()
    assert rows[0]["sector"] == "Tourism and Hospitality" and rows[0]["district"] == "Galle" and rows[0]["assessed_by"] is None


def test_reports_saved_before_estimates_still_load(client):
    import json
    import sqlite3
    from app import main
    ex = client.get("/examples/application").json()
    r = client.post("/assess/application", json={"loan_ref": "SME-TEST-1", "inputs": ex}).json()
    with sqlite3.connect(main.service().audit.path) as c:
        res = json.loads(c.execute("SELECT result FROM assessments WHERE id = ?", (r["id"],)).fetchone()[0])
        for m in res["macro"]:
            for k in ("published_value", "origin", "estimated", "estimate_method"):
                m.pop(k)
        c.execute("UPDATE assessments SET result = ? WHERE id = ?", (json.dumps(res), r["id"]))
    old = client.get(f"/assessments/{r['id']}")
    assert old.status_code == 200
    assert any(m["estimated"] and m["estimate_method"] == "carried forward" for m in old.json()["macro"])


def test_impossible_repayment_history_is_rejected(client):
    ex = client.get("/examples/behavioural").json()
    ex.pop("repayment_history", None)
    full = {"paid_share": 1.0, "days_past_due": 0}
    bad = client.post("/assess/behavioural", json={"inputs": ex, "loan_ref": "TEST-HIST-1",
                                                           "repayment_history": [full] * 11 + [{"paid_share": 0.5, "days_past_due": 0}]})
    assert bad.status_code == 422 and "0 days past due" in bad.json()["detail"]
