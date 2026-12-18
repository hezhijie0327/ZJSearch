# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The auth HTTP surface: the login page, the OIDC round trip and the
key-management API.

``before_request`` is the identity bind point: in ``oidc`` mode every
request gets its account bound (session cookie or bearer key), un-
authenticated page requests 302 to ``/?auth=required`` and un-authenticated
``/api/v1`` calls answer 401 JSON; in ``anonymous`` mode it binds the
shared public account and lets everything through -- today's behaviour.
"""

from __future__ import annotations

import math
import time
import typing as t

import flask
from searx.extended_types import sxng_request

from searx.zjsearch import apikit
from searx.zjsearch.auth import keys as keys_store
from searx.zjsearch.auth import service
from searx.zjsearch.auth.providers import oidc

# paths that never require a credential (assets, the login round trip
# itself, the crawler/browser documents, and the browser address bar's
# OpenSearch suggestion fetch -- Firefox sends it without cookies)
PUBLIC_PREFIXES = ("/static", "/login", "/logout", "/sw.js", "/robots.txt")
PUBLIC_SUFFIXES = (
    "/manifest.json",
    "/opensearch.xml",
    "/favicon.ico",
    apikit.rule("/suggest"),  # follows API_PREFIX if the API version bumps
)


def _is_public(path: str) -> bool:
    if path.startswith(PUBLIC_PREFIXES):
        return True
    return any(path.endswith(suffix) for suffix in PUBLIC_SUFFIXES)


def _before_request():
    service.bind_request_account()
    if service.mode() == "anonymous":
        return None  # the shared account is the whole story
    if sxng_request.path in ("/login/start", "/login/callback", "/logout"):
        return None
    if _is_public(sxng_request.path):
        return None
    if service.request_account() is not None:
        return None
    if sxng_request.path.startswith("/api/"):
        return apikit.json({"error": "authentication required"}, 401)
    # EVERY content page is gated (the classic search results ride INSIDE
    # the page -- a page pass would leak the search itself): bounce to
    # the home shell, where the client pops the sign-in dialog off
    # ``globals.auth``
    if sxng_request.path != "/":
        return flask.redirect("/?auth=required")


def login_start() -> t.Any:
    """The SSO hop: a fresh signed state, then the provider."""
    if service.mode() != "oidc":
        flask.abort(404)
    state, verifier = oidc.new_state()
    url = oidc.authorize_url(state, verifier)
    if url is None:
        flask.abort(503)
    return flask.redirect(url)


def login_callback() -> t.Any:
    """The provider's redirect: code -> account -> signed session cookie."""
    if service.mode() != "oidc":
        flask.abort(404)
    code = str(sxng_request.args.get("code") or "")
    state = str(sxng_request.args.get("state") or "")
    resolved = oidc.exchange(code, state) if code and state else None
    if not resolved:
        import logging  # pylint: disable=import-outside-toplevel

        logging.getLogger("zjsearch_oidc").warning(
            "login callback rejected: code=%s state_present=%s error_param=%s",
            bool(code),
            bool(state),
            sxng_request.args.get("error"),
        )
        return flask.redirect("/?auth=failed")
    account, display = resolved
    # the human-readable name rides the SIGNED flask session (a separate
    # cookie from zjs_session) -- /api/v1/me reads it for the display name
    flask.session["zjs_display"] = display
    resp = flask.redirect("/")
    resp.set_cookie(
        service.SESSION_COOKIE,
        service.issue_session(account),
        max_age=service.SESSION_TTL_DAYS_DEFAULT * 86_400,
        httponly=True,
        samesite="Lax",
        secure=bool(oidc.base_url().startswith("https://")),
    )
    return resp


def logout() -> t.Any:
    """POST only: SameSite=Lax still sends the cookie on a top-level GET
    navigation, so a GET logout is CSRF-able by any link; the client posts
    a hidden form and follows the redirect."""
    resp = flask.redirect("/")
    resp.delete_cookie(service.SESSION_COOKIE)
    return resp


def me() -> flask.Response:
    """The caller's identity (the whoami of the /api/v1 surface): the
    account, the auth mode and the role (user | admin)."""
    account = service.current_account()
    display = flask.session.get("zjs_display") or ""
    return apikit.json(
        {
            "account": account,
            "display": display or account,
            "mode": service.mode(),
            "admin": service.is_admin(account),
        }
    )


def _keys_available() -> None:
    """API keys only exist where identity does: the anonymous deployment
    needs no credential, and a key minted there would belong to the shared
    account -- it must never survive a switch to oidc."""
    if service.mode() != "oidc":
        flask.abort(404)


def keys_list() -> flask.Response:
    _keys_available()
    return apikit.json({"keys": keys_store.list_keys(service.current_account())})


def _parse_expires_at(payload: dict[str, t.Any]) -> float | None:
    """The optional ``expires_at`` (epoch ms); ``None`` means never expires."""
    raw = payload.get("expires_at")
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        apikit.api_error(400, "expires_at must be epoch milliseconds")
    value = float(raw)
    if not math.isfinite(value):
        apikit.api_error(400, "expires_at must be epoch milliseconds")
    if value <= time.time() * 1000:
        apikit.api_error(400, "expires_at must be in the future")
    return value


def keys_create() -> flask.Response:
    _keys_available()
    payload = sxng_request.get_json(silent=True) or {}
    key = keys_store.create_key(
        service.current_account(),
        str(payload.get("label") or ""),
        _parse_expires_at(payload),
    )
    # a new resource: 201 with its own address (the id is the locator)
    resp = apikit.json({"key": key}, 201)
    resp.headers["Location"] = apikit.rule(f"/keys/{key['id']}")
    return resp


def keys_revoke(key_id: str) -> flask.Response:
    _keys_available()
    ok = keys_store.revoke_key(service.current_account(), key_id)
    return apikit.json({"ok": ok})


def install(app: flask.Flask) -> None:
    """The identity bind point + the auth routes."""
    app.add_url_rule("/login/start", "zjs_auth_login_start", login_start, methods=["GET"])
    app.add_url_rule("/login/callback", "zjs_auth_login_callback", login_callback, methods=["GET"])
    app.add_url_rule("/logout", "zjs_auth_logout", logout, methods=["POST"])
    app.add_url_rule(apikit.rule("/me"), "zjs_auth_me", me, methods=["GET"])
    app.add_url_rule(apikit.rule("/keys"), "zjs_auth_keys", keys_list, methods=["GET"])
    app.add_url_rule(apikit.rule("/keys"), "zjs_auth_keys_create", keys_create, methods=["POST"])
    app.add_url_rule(apikit.rule("/keys/<key_id>"), "zjs_auth_keys_revoke", keys_revoke, methods=["DELETE"])

    def _auth_global() -> dict[str, t.Any]:
        account = service.request_account()
        return {
            "mode": service.mode(),
            "authenticated": service.authenticated(),
            # the client's admin-only entries (the stats reset) gate on it
            "admin": bool(account) and service.is_admin(account),
        }

    app.jinja_env.globals["zjs_auth"] = _auth_global
    app.before_request(_before_request)
