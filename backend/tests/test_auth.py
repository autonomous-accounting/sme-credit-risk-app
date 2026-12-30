"""Clerk session-token verification and role checks, with a locally generated signing key (no network)."""
import base64
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main
from app.auth import ClerkAuth, issuer_from_publishable_key

ISS = "https://example-app-12.clerk.accounts.dev"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJWKS:
    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": KEY.public_key()})()


def token(sub="user_1", role=None, azp="http://localhost:3000", exp_in=300, iss=ISS, key=KEY):
    now = int(time.time())
    claims = {"sub": sub, "iss": iss, "iat": now, "nbf": now, "exp": now + exp_in, "azp": azp, "name": "Test Officer"}
    if role:
        claims["metadata"] = {"role": role}
    return jwt.encode(claims, key, algorithm="RS256")


@pytest.fixture
def clerk():
    return ClerkAuth(issuer=ISS, authorized_parties=["http://localhost:3000"], jwks_client=FakeJWKS())


def test_issuer_from_publishable_key():
    pk = "pk_test_" + base64.b64encode(b"example-app-12.clerk.accounts.dev$").decode().rstrip("=")
    assert issuer_from_publishable_key(pk) == ISS


def test_valid_token_gives_user_and_role(clerk):
    u = clerk.user_from_header(f"Bearer {token(role='admin')}")
    assert u.id == "user_1" and u.is_admin and u.name == "Test Officer"
    assert clerk.user_from_header(f"Bearer {token()}").role == "officer"
    assert clerk.user_from_header(f"Bearer {token(role='superuser')}").role == "officer"  # unknown roles fall back


@pytest.mark.parametrize("bad", [
    lambda: None,
    lambda: "Basic abc",
    lambda: f"Bearer {token(exp_in=-60)}",
    lambda: f"Bearer {token(iss='https://evil.example')}",
    lambda: f"Bearer {token(azp='https://evil.example')}",
    lambda: f"Bearer {token(key=rsa.generate_private_key(public_exponent=65537, key_size=2048))}",
])
def test_rejects_missing_expired_or_foreign_tokens(clerk, bad):
    with pytest.raises(HTTPException) as e:
        clerk.user_from_header(bad())
    assert e.value.status_code == 401


def test_api_requires_sign_in_and_admin_for_macro_updates(client, clerk):
    from app.auth import make_dependencies
    cu, ra, _ = make_dependencies(lambda: clerk)
    old_cu, old_ra = main.current_user, main.require_admin
    main.app.dependency_overrides[old_cu] = cu
    main.app.dependency_overrides[old_ra] = ra
    try:
        assert client.get("/health").status_code == 200  # public
        assert client.get("/assessments").status_code == 401
        officer = {"Authorization": f"Bearer {token(sub='user_officer')}"}
        admin = {"Authorization": f"Bearer {token(sub='user_admin', role='admin')}"}
        assert client.get("/me", headers=officer).json()["role"] == "officer"
        body = {"period": "2025-12", "series": "ccpi_yoy_pct", "value": 2.1, "source": "test"}
        assert client.put("/macro/national", json=body, headers=officer).status_code == 403
        assert client.put("/macro/national", json=body, headers=admin).status_code == 200
        ex = client.get("/examples/application", headers=officer).json()
        r = client.post("/assess/application", json={"loan_ref": "SME-TEST-1", "inputs": ex}, headers=officer)
        assert r.status_code == 200 and r.json()["assessed_by"]["id"] == "user_officer"
        rows = client.get("/assessments", headers=officer).json()
        assert rows[0]["assessed_by"] == "Test Officer"
    finally:
        main.app.dependency_overrides.clear()


def test_production_requires_clerk(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("CLERK_PUBLISHABLE_KEY", raising=False)
    monkeypatch.delenv("CLERK_ISSUER", raising=False)
    with pytest.raises(RuntimeError):
        ClerkAuth.from_env()
