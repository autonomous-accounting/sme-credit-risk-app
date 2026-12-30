"""Clerk authentication for the API.

The frontend signs bankers in with Clerk and sends the Clerk session token as `Authorization: Bearer <token>`.
This module verifies that token against the Clerk instance's public keys (JWKS), so the API is protected on its
own, not only the pages.

Configuration (environment):
  CLERK_PUBLISHABLE_KEY   the instance's publishable key (pk_test_... / pk_live_...); the issuer is derived from it
  CLERK_ISSUER            alternatively, the issuer URL directly (https://<your-instance>.clerk.accounts.dev)
  CLERK_AUTHORIZED_PARTIES comma-separated frontend origins allowed to obtain tokens (checked against `azp`)
  APP_ENV=production      refuse to start without Clerk configured

Roles come from the user's Clerk public metadata, exposed in the session token by adding this custom claim in
Clerk (Sessions -> Customize session token):
  {"metadata": "{{user.public_metadata}}", "email": "{{user.primary_email_address}}", "name": "{{user.full_name}}"}
and setting public metadata on each user:
  {"role": "admin"}                        sees every assessment and maintains the economic data
  {"role": "manager", "branch": "Galle"}   sees the branch's assessments and records loan outcomes
  {"branch": "Galle"}                      credit officer: sees only the assessments they ran

Without Clerk configured (local development), every request runs as a local demo administrator and /health
reports auth as disabled; the frontend shows a banner.
"""
import base64
import os
from dataclasses import dataclass

import jwt
from fastapi import Header, HTTPException

ROLES = ("officer", "manager", "admin")


@dataclass(frozen=True)
class User:
    id: str
    role: str = "officer"
    name: str | None = None
    email: str | None = None
    branch: str | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


LOCAL_USER = User(id="local-demo", role="admin", name="Local demo user")


def issuer_from_publishable_key(pk: str) -> str:
    """pk_test_<base64("<frontend-api-host>$")> -> https://<frontend-api-host>"""
    body = pk.split("_", 2)[2]
    host = base64.b64decode(body + "=" * (-len(body) % 4)).decode().rstrip("$")
    return f"https://{host}"


class ClerkAuth:
    def __init__(self, issuer: str | None = None, publishable_key: str | None = None,
                 authorized_parties: list[str] | None = None, jwks_client=None, leeway: int = 5):
        if not issuer and publishable_key:
            issuer = issuer_from_publishable_key(publishable_key)
        self.issuer = issuer.rstrip("/") if issuer else None
        self.authorized_parties = [p.strip() for p in (authorized_parties or []) if p.strip()]
        self.leeway = leeway
        self._jwks = jwks_client or (jwt.PyJWKClient(f"{self.issuer}/.well-known/jwks.json", cache_keys=True)
                                     if self.issuer else None)

    @classmethod
    def from_env(cls) -> "ClerkAuth":
        a = cls(issuer=os.environ.get("CLERK_ISSUER"), publishable_key=os.environ.get("CLERK_PUBLISHABLE_KEY"),
                authorized_parties=os.environ.get("CLERK_AUTHORIZED_PARTIES", "").split(","))
        if os.environ.get("APP_ENV") == "production" and not a.enabled:
            raise RuntimeError("APP_ENV=production requires CLERK_PUBLISHABLE_KEY or CLERK_ISSUER")
        return a

    @property
    def enabled(self) -> bool:
        return self.issuer is not None

    def verify(self, token: str) -> User:
        try:
            key = self._jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=["RS256"], issuer=self.issuer, leeway=self.leeway,
                                options={"require": ["exp", "iat", "sub", "iss"]})
        except jwt.PyJWTError as e:
            raise HTTPException(401, f"invalid session token: {e}") from e
        azp = claims.get("azp")
        if self.authorized_parties and azp not in self.authorized_parties:
            raise HTTPException(401, "token was issued for a different origin")
        meta = claims.get("metadata") or {}
        meta = meta if isinstance(meta, dict) else {}
        role, branch = meta.get("role"), meta.get("branch")
        return User(id=claims["sub"], role=role if role in ROLES else "officer",
                    name=claims.get("name") or None, email=claims.get("email") or None,
                    branch=branch.strip() or None if isinstance(branch, str) else None)

    def user_from_header(self, authorization: str | None) -> User:
        if not self.enabled:
            return LOCAL_USER
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(401, "sign in required")
        return self.verify(authorization.split(" ", 1)[1].strip())


def make_dependencies(get_auth):
    """FastAPI dependencies bound to a ClerkAuth provider (a callable, so tests can swap it)."""

    def current_user(authorization: str | None = Header(None)) -> User:
        return get_auth().user_from_header(authorization)

    def require_admin(authorization: str | None = Header(None)) -> User:
        u = current_user(authorization)
        if not u.is_admin:
            raise HTTPException(403, "administrator role required")
        return u

    def require_manager(authorization: str | None = Header(None)) -> User:
        u = current_user(authorization)
        if u.role not in ("manager", "admin"):
            raise HTTPException(403, "manager role required")
        return u

    return current_user, require_admin, require_manager
