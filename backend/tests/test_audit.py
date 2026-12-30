"""Decisions, outcomes and who can see them. Every test runs on SQLite, and on PostgreSQL when TEST_DATABASE_URL is
set. PostgreSQL tests use a temporary schema of their own, which is dropped afterwards."""
import datetime as dt
import os
import uuid

import pytest
from fastapi.testclient import TestClient

from app import main
from app.auth import User
from app.performance import defaulted_within_horizon, is_override
from app.service import Service
from conftest import BACKEND

ADMIN = User("u-admin", "admin", "Admin")
OFFICER = User("u-officer", "officer", "Officer A", branch="Galle")
OTHER = User("u-other", "officer", "Officer B", branch="Galle")
MANAGER = User("u-manager", "manager", "Manager Galle", branch="Galle")
KANDY = User("u-kandy", "manager", "Manager Kandy", branch="Kandy")
NO_BRANCH = User("u-nobranch", "manager", "Manager without a branch")


@pytest.fixture(scope="module", params=["sqlite", "postgresql"])
def service(request, tmp_path_factory):
    url, schema = None, None
    if request.param == "postgresql":
        url = os.environ.get("TEST_DATABASE_URL")
        if not url:
            pytest.skip("TEST_DATABASE_URL not set")
        import psycopg
        schema = f"test_{uuid.uuid4().hex}"
        with psycopg.connect(url) as c:
            c.execute(f"CREATE SCHEMA {schema}")
        test_url = f"{url}{'&' if '?' in url else '?'}options=-csearch_path%3D{schema}"
    s = Service(BACKEND / "bundles" / "s2-2026.01", tmp_path_factory.mktemp("audit"), test_url if schema else None)
    assert s.audit.backend == request.param
    yield s
    if schema:
        with psycopg.connect(url) as c:
            c.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def api(service, monkeypatch):
    """call(user, method, path, body) against the real routes, with the role checks in place."""
    monkeypatch.setattr(main, "service", lambda: service)
    current = {}

    class FakeAuth:
        enabled = True

        def user_from_header(self, _):
            return current["user"]
    monkeypatch.setattr(main, "auth", lambda: FakeAuth())
    client = TestClient(main.app)

    def call(user, method, path, body=None):
        current["user"] = user
        return client.request(method, path, json=body)
    return call


def new(api, user=OFFICER, kind="application", period="2024-06", ref="SME-1", index=0):
    ex = api(user, "GET", f"/examples/{kind}?index={index}").json()
    r = api(user, "POST", f"/assess/{kind}", {"loan_ref": ref, "inputs": ex, "scoring_period": period})
    assert r.status_code == 200, r.text
    return r.json()


def test_each_role_sees_only_its_own_scope(api):
    a = new(api, ref="SCOPE-1")
    path = f"/assessments/{a['id']}"
    assert {u.id: api(u, "GET", path).status_code for u in (OFFICER, MANAGER, ADMIN, OTHER, KANDY, NO_BRANCH)} == {
        "u-officer": 200, "u-manager": 200, "u-admin": 200, "u-other": 404, "u-kandy": 404, "u-nobranch": 404}
    listed = lambda u: a["id"] in {x["id"] for x in api(u, "GET", "/assessments").json()}
    assert listed(OFFICER) and listed(MANAGER) and listed(ADMIN)
    assert not listed(OTHER) and not listed(KANDY) and not listed(NO_BRANCH)
    assert api(OTHER, "GET", "/stats").json()["total"] == 0 and api(OFFICER, "GET", "/stats").json()["total"] >= 1
    # writing is scoped too, and gives the same answer as an unknown id
    assert api(OTHER, "POST", f"{path}/decision", {"decision": "refer"}).status_code == 404
    assert api(KANDY, "POST", f"{path}/outcome", {"status": "repaid", "observed_on": "2025-01-01"}).status_code == 404


def test_search_by_loan_reference_ignores_case(api):
    a = new(api, ref="Find/Me-77")
    assert [x["id"] for x in api(OFFICER, "GET", "/assessments?q=find/me").json()] == [a["id"]]


def test_decision_is_recorded_and_an_override_needs_a_reason(api):
    a = new(api, ref="DEC-1")
    path = f"/assessments/{a['id']}"
    in_line = a["in_line_decisions"][0]
    r = api(OFFICER, "POST", f"{path}/decision", {"decision": in_line})
    assert r.status_code == 200 and r.json()["decisions"][0]["override"] is False
    out = next(d for d in ("approve", "decline") if d not in a["in_line_decisions"])
    for reason in (None, "   ", "short"):
        r = api(OFFICER, "POST", f"{path}/decision", {"decision": out, "reason": reason})
        assert r.status_code == 422 and "reason" in r.json()["detail"]
    r = api(OFFICER, "POST", f"{path}/decision", {"decision": out, "reason": "Site visit contradicts the accounts"})
    d = r.json()["decisions"]
    assert [x["decision"] for x in d] == [out, in_line]  # newest first, and the earlier one is kept
    assert d[0]["override"] and d[0]["recorded_by"] == "Officer A"
    assert api(OFFICER, "GET", "/assessments?q=DEC-1").json()[0]["decision"] == out
    assert api(OFFICER, "POST", f"{path}/decision", {"decision": "monitor"}).status_code == 422  # for existing borrowers only


def test_outcome_needs_a_manager_and_sensible_dates(api):
    a = new(api, ref="OUT-1")
    path = f"/assessments/{a['id']}/outcome"
    good = {"status": "defaulted", "observed_on": "2025-07-01", "default_date": "2025-02-10"}
    assert api(OFFICER, "POST", path, good).status_code == 403
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    for bad in ({"default_date": None}, {"observed_on": tomorrow}, {"observed_on": "2024-01-01"},
                {"default_date": "2025-08-01"}, {"default_date": "2024-01-01"}, {"status": "performing"}):
        assert api(MANAGER, "POST", path, {**good, **bad}).status_code == 422, bad
    r = api(MANAGER, "POST", path, good)
    assert r.status_code == 200 and r.json()["outcomes"][0]["default_date"] == "2025-02-10"


def test_performance_counts_only_known_twelve_month_outcomes(api):
    who = User("u-perf", "manager", "Perf", branch="Perf")
    cases = [({"status": "defaulted", "observed_on": "2025-07-01", "default_date": "2025-06-30"}, True),
             ({"status": "defaulted", "observed_on": "2025-08-01", "default_date": "2025-07-01"}, False),
             ({"status": "performing", "observed_on": "2025-06-01"}, False),
             ({"status": "performing", "observed_on": "2025-05-31"}, None),
             ({"status": "repaid", "observed_on": "2024-09-01"}, False),
             ({"status": "not_disbursed", "observed_on": "2024-09-01"}, None), (None, None)]
    pds = []
    for i, (o, expected) in enumerate(cases):
        a = new(api, who, ref=f"PERF-{i}", index=i)
        if o:
            assert api(who, "POST", f"/assessments/{a['id']}/outcome", o).status_code == 200
        assert defaulted_within_horizon("2024-06", o) is expected, o
        if expected is not None:
            pds.append(a["pd"])
    assert api(OFFICER, "GET", "/performance").status_code == 403
    p = api(who, "GET", "/performance").json()["application"]
    assert (p["assessments"], p["matured"], p["defaults"], p["default_rate"]) == (7, 4, 1, 0.25)
    assert p["mean_pd"] == pytest.approx(sum(pds) / 4) and p["enough_data"] is False
    assert p["auc"] == pytest.approx(sum((pds[0] > x) + 0.5 * (pds[0] == x) for x in pds[1:]) / 3)
    assert sum(t["matured"] for t in p["by_tier"]) == 4


def test_override_rule_follows_the_suggested_action():
    assert not is_override("application", "Low (<5%)", "approve") and is_override("application", "Critical (>=35%)", "approve")
    assert not is_override("behavioural", "High (15-35%)", "contact_borrower") and is_override("behavioural", "High (15-35%)", "no_action")


@pytest.mark.parametrize("missing", ["DATABASE_URL", "CLERK_ISSUER"])
def test_production_will_not_start_without_its_settings(monkeypatch, tmp_path, missing):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("CLERK_PUBLISHABLE_KEY", raising=False)
    monkeypatch.setenv("CLERK_ISSUER", "https://example.clerk.accounts.dev")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused")
    monkeypatch.delenv(missing)
    main.service.cache_clear(); main.auth.cache_clear()
    try:
        with pytest.raises(RuntimeError, match=missing), TestClient(main.app):
            pass
    finally:
        main.service.cache_clear(); main.auth.cache_clear()


def test_branch_and_manager_role_come_from_the_token():
    from test_auth import ISS, KEY, FakeJWKS
    import time

    import jwt
    from app.auth import ClerkAuth
    now = int(time.time())
    tok = jwt.encode({"sub": "u", "iss": ISS, "iat": now, "exp": now + 60, "metadata": {"role": "manager", "branch": " Galle "}},
                     KEY, algorithm="RS256")
    u = ClerkAuth(issuer=ISS, jwks_client=FakeJWKS()).verify(tok)
    assert u.role == "manager" and u.branch == "Galle" and not u.is_admin
