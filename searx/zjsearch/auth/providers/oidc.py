# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The OIDC provider (authorization-code flow, discovery-driven).

A minimal standards implementation over plain HTTP -- no IdP SDK: the
well-known document gives the endpoints, the code exchange rides the
token endpoint, and the account comes from the USERINFO endpoint (the
id_token is intentionally not trusted directly -- userinfo confirms the
subject over the same TLS channel the token arrived on).  Cloudflare
Zero Trust and any standard provider work as-is.

Config (``zjsearch.auth.oidc``): ``issuer`` / ``client_id`` /
``client_secret`` / optional ``scope`` (default ``openid email
profile``).  The redirect URI is ``<server.base_url>/login/callback``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
import typing as t

import requests

from searx import settings as sxng_settings
from searx.zjsearch.auth import service

DISCOVERY_TIMEOUT = 10.0
TOKEN_TIMEOUT = 15.0
"""The discovery/exchange budgets -- a hung IdP must not wedge the login."""

_STATE_TTL = 600.0


def base_url() -> str:
    """The instance base url (upstream ``server.base_url``; the redirect
    URI rides on it)."""
    return str(sxng_settings.get("server", {}).get("base_url") or "").rstrip("/")


def redirect_uri() -> str:
    return base_url() + "/login/callback"


def _discovery() -> dict[str, t.Any] | None:
    issuer = str(service.oidc_cfg().get("issuer") or "").rstrip("/")
    if not issuer:
        return None
    try:
        resp = requests.get(issuer + "/.well-known/openid-configuration", timeout=DISCOVERY_TIMEOUT)
        resp.raise_for_status()
        doc = resp.json()
    except Exception:  # pylint: disable=broad-exception-caught
        return None
    if not all(str(doc.get(key) or "").strip() for key in ("authorization_endpoint", "token_endpoint", "userinfo_endpoint")):
        return None
    return doc


def _sign_state(value: str) -> str:
    sig = hmac.new(service.oauth_state_secret(), value.encode(), hashlib.sha256).hexdigest()
    return f"{value}.{sig}"


def _check_state(signed: str) -> str | None:
    value, _, sig = signed.rpartition(".")
    expect = hmac.new(service.oauth_state_secret(), value.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expect):
        return None
    issued = int(value.split(".", 1)[0])
    if time.time() - issued > _STATE_TTL:
        return None
    return value


def new_state() -> str:
    """A signed ``ts.random`` state (CSRF + replay window)."""
    return _sign_state(f"{int(time.time())}.{secrets.token_urlsafe(16)}")


def authorize_url(state: str) -> str | None:
    """The provider's authorization redirect target (``None`` when the
    provider block/discovery is unusable)."""
    doc = _discovery()
    if doc is None:
        return None
    block = service.oidc_cfg()
    scope = str(block.get("scope") or "openid email profile")
    query = requests.Request(
        "GET",
        doc["authorization_endpoint"],
        params={
            "client_id": str(block.get("client_id")),
            "redirect_uri": redirect_uri(),
            "response_type": "code",
            "scope": scope,
            "state": state,
        },
    ).prepare().url
    return query


def exchange(code: str, state: str) -> str | None:
    """The code -> userinfo -> account exchange.  ``None`` on any
    failure (the login page stays honest)."""
    signed_state = _check_state(state)
    if signed_state is None:
        return None
    doc = _discovery()
    if doc is None:
        return None
    block = service.oidc_cfg()
    try:
        resp = requests.post(
            doc["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri(),
                "client_id": str(block.get("client_id")),
                "client_secret": str(block.get("client_secret")),
            },
            timeout=TOKEN_TIMEOUT,
        )
        resp.raise_for_status()
        access = str(resp.json().get("access_token") or "")
        if not access:
            return None
        profile = requests.get(
            doc["userinfo_endpoint"],
            headers={"Authorization": f"Bearer {access}"},
            timeout=TOKEN_TIMEOUT,
        )
        profile.raise_for_status()
        info = profile.json()
    except Exception:  # pylint: disable=broad-exception-caught
        return None
    account = str(info.get("sub") or info.get("email") or "").strip()
    return account or None


# the discovery cache (one fetch per process per login; the provider's
# own well-known document is the freshness contract)
__all__ = ["authorize_url", "base_url", "exchange", "new_state", "redirect_uri"]

# keep base64 imported for the state packing future (nonce rides the same
# signed envelope when the flow grows PKCE)
_ = base64
