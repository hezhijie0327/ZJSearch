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

import logging

import requests

from searx import settings as sxng_settings
from searx.extended_types import sxng_request
from searx.zjsearch.auth import service

logger = logging.getLogger('zjsearch_oidc')

DISCOVERY_TIMEOUT = 10.0
TOKEN_TIMEOUT = 15.0
"""The discovery/exchange budgets -- a hung IdP must not wedge the login."""

_STATE_TTL = 600.0


def base_url() -> str:
    """The instance base url (the redirect URI rides on it), three
    fallbacks: ``zjsearch.auth.base_url`` (our block), the upstream
    ``server.base_url``, else the REQUEST's own origin -- Cloudflare
    requires the ABSOLUTE url and it must match one of the application's
    registered redirect urls."""
    for source in (
        str(service.cfg().get("base_url") or ""),
        str(sxng_settings.get("server", {}).get("base_url") or ""),
    ):
        configured = source.strip().rstrip("/")
        if configured:
            return configured
    try:
        return sxng_request.url_root.rstrip("/")
    except RuntimeError:  # outside a request (no login flow possible)
        return ""


def redirect_uri() -> str:
    return base_url() + "/login/callback"


_DISCOVERY_TTL = 300.0
_DISCOVERY_CACHE: dict[str, tuple[float, dict[str, t.Any]]] = {}


def _discovery() -> dict[str, t.Any] | None:
    """The provider's well-known document, cached per issuer for
    _DISCOVERY_TTL: one login calls it twice (authorize_url + exchange)
    and both fetches sat on the login critical path.  The TTL honors the
    freshness contract (the provider rotates endpoints rarely; five
    minutes bounds a rotation's visibility)."""
    issuer = str(service.oidc_cfg().get("issuer") or "").rstrip("/")
    if not issuer:
        return None
    now = time.monotonic()
    hit = _DISCOVERY_CACHE.get(issuer)
    if hit and now < hit[0]:
        return hit[1]
    try:
        resp = requests.get(issuer + "/.well-known/openid-configuration", timeout=DISCOVERY_TIMEOUT)
        resp.raise_for_status()
        doc = resp.json()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("oidc discovery failed: %r", exc)
        return None
    if not all(
        str(doc.get(key) or "").strip() for key in ("authorization_endpoint", "token_endpoint", "userinfo_endpoint")
    ):
        return None
    _DISCOVERY_CACHE[issuer] = (now + _DISCOVERY_TTL, doc)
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


def new_state() -> tuple[str, str]:
    """A signed ``ts.random.verifier`` state envelope plus the PKCE
    verifier that travels INSIDE it (the signed state is the carrier:
    the callback can only recover a verifier the server itself minted)."""
    verifier = secrets.token_urlsafe(48)
    return _sign_state(f"{int(time.time())}.{secrets.token_urlsafe(16)}.{verifier}"), verifier


def authorize_url(state: str, verifier: str) -> str | None:
    """The provider's authorization redirect target (``None`` when the
    provider block/discovery is unusable).  PKCE S256: the challenge is
    the base64url(SHA256(verifier)) -- Cloudflare Zero Trust requires
    it.  The verifier travels IN the signed state (the callback recovers
    it for the token exchange); the challenge is computed from the
    VERIFIER itself, never from a slice of the signed state."""
    doc = _discovery()
    if doc is None:
        return None
    block = service.oidc_cfg()
    scope = str(block.get("scope") or "openid email profile")
    params: dict[str, str] = {
        "client_id": str(block.get("client_id")),
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": scope,
        "state": state,
    }
    if service.oidc_pkce():
        # S256 by default (Cloudflare Zero Trust requires it); providers
        # without PKCE support turn it off in the settings block
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        params["code_challenge"] = challenge
        params["code_challenge_method"] = "S256"
    query = requests.Request("GET", doc["authorization_endpoint"], params=params).prepare().url
    return query


def exchange(code: str, state: str) -> tuple[str, str, str] | None:
    """The code -> userinfo -> account exchange:
    ``(account, display, picture)``, ``None`` on any failure (the login
    page stays honest).  ``picture`` is the provider's avatar URL claim
    ('' when the provider ships none -- Cloudflare often does)."""
    signed_state = _check_state(state)
    if signed_state is None:
        return None
    verifier = signed_state.rsplit(".", 1)[-1]
    doc = _discovery()
    if doc is None:
        return None
    block = service.oidc_cfg()
    try:
        # NO automatic redirect following: a token endpoint that answers a
        # POST with a 302 is REJECTING the exchange (following it lands on
        # a 200 HTML page that reads as a JSONDecodeError)
        resp = requests.post(
            doc["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri(),
                "client_id": str(block.get("client_id")),
                "client_secret": str(block.get("client_secret")),
                **({"code_verifier": verifier} if service.oidc_pkce() else {}),
            },
            timeout=TOKEN_TIMEOUT,
            allow_redirects=False,
        )
        # a successful exchange's body IS the bearer credential: log the
        # metadata only, never the body (the failure branch below carries
        # the exception with its own excerpt)
        logger.info(
            "oidc token exchange: status=%s type=%s location=%r",
            resp.status_code,
            resp.headers.get("Content-Type"),
            resp.headers.get("Location"),
        )
        resp.raise_for_status()
        access = str(resp.json().get("access_token") or "")
        if not access:
            # no token in the body: the excerpt carries no credential
            logger.warning("oidc token exchange returned no access_token: %s", resp.text[:200])
            return None
        profile = requests.get(
            doc["userinfo_endpoint"],
            headers={"Authorization": f"Bearer {access}"},
            timeout=TOKEN_TIMEOUT,
        )
        profile.raise_for_status()
        info = profile.json()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("oidc code exchange failed: %r", exc)
        return None
    account = str(info.get("sub") or info.get("email") or "").strip()
    if not account:
        return None
    display = str(info.get("email") or info.get("preferred_username") or "").strip()
    picture = str(info.get("picture") or "").strip()
    return account, display, picture


__all__ = ["authorize_url", "base_url", "exchange", "new_state", "redirect_uri"]
