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
# itself, the crawler/browser documents, the browser address bar's
# OpenSearch suggestion fetch -- Firefox sends it without cookies -- and
# the public share lane: the token in the url IS the credential)
PUBLIC_PREFIXES = ("/static", "/login", "/logout", "/sw.js", "/robots.txt", "/s/")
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
    account, display, picture = resolved
    # the provider's display + picture ride the ACCOUNT row (service-level
    # upsert, the user's own edits kept): one home shared by every session
    # and API key -- the old flask-session carrier answered only the
    # browser that logged in
    service.note_source_profile(account, display, picture)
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


def _me_doc() -> dict[str, t.Any]:
    """The identity document shared by GET and PATCH /me: the account,
    the RESOLVED display (the user's custom name, else the provider's
    data, else the raw account) with the custom/source legs the edit
    dialog needs, and the RESOLVED avatar (the custom upload's versioned
    url, else the provider's picture url, else '')."""
    account = service.current_account()
    profile = service.get_profile(account)
    avatar = ""
    if profile["has_avatar"]:
        avatar = apikit.rule("/me/avatar") + f"?v={int(profile['avatar_updated'])}"
    elif profile["picture"]:
        avatar = profile["picture"]
    return {
        "account": account,
        "display": profile["custom"] or profile["source"] or account,
        "custom": profile["custom"],
        "source": profile["source"],
        "avatar": avatar,
        "picture": profile["picture"],
        "avatar_custom": profile["has_avatar"],
        "mode": service.mode(),
        "admin": service.is_admin(account),
    }


def me() -> flask.Response:
    """The caller's identity (the whoami of the /api/v1 surface)."""
    return apikit.json(_me_doc())


def me_patch() -> flask.Response:
    """``PATCH /me`` -- set or clear the account's OWN display name (oidc
    mode only: the anonymous deployment's shared account has no identity
    to rename).  ``display: ""`` clears the custom name -- the resolved
    display reverts to the provider's data."""
    _keys_available()
    payload = sxng_request.get_json(silent=True) or {}
    if "display" not in payload:
        apikit.api_error(422, "display required")
    if not isinstance(payload["display"], str):
        apikit.api_error(400, "display must be a string")
    service.set_display_name(payload["display"])
    return apikit.json(_me_doc())


AVATAR_MAX_BYTES = 300_000
"""The custom avatar's size cap -- the client downscales to 256px before
upload, so the honest uploads land an order of magnitude below it."""


def avatar_serve() -> flask.Response:
    """``GET /me/avatar`` -- the custom avatar's bytes (the me document's
    resolved ``avatar`` url points here when one exists).  The ``?v=`` the
    document carries rides ``avatar_updated``, so a re-upload's new url
    busts every cache; no custom avatar answers 404 (the client falls
    back to the provider's picture, then the letter round)."""
    served = service.avatar_bytes()
    if served is None:
        flask.abort(404)
    blob, ctype = served
    return flask.Response(
        blob,
        mimetype=ctype,
        headers={"Cache-Control": "private, max-age=86400"},
    )


def avatar_upload() -> flask.Response:
    """``POST /me/avatar`` -- the multipart upload (one ``file`` part, an
    image, pre-downscaled client-side).  Image types only, capped; the
    me document answers so the caller swaps its state in place."""
    _keys_available()
    file = sxng_request.files.get("file")
    if file is None or not file.filename:
        apikit.api_error(422, "file required")
    ctype = (file.mimetype or "").split(";")[0].strip().lower()
    if not ctype.startswith("image/"):
        apikit.api_error(400, "avatar must be an image")
    blob = file.read()
    if not blob:
        apikit.api_error(422, "avatar is empty")
    if len(blob) > AVATAR_MAX_BYTES:
        apikit.api_error(413, "avatar too large (downscale to 256px)")
    service.set_avatar(blob, ctype)
    return apikit.json(_me_doc())


def avatar_delete() -> flask.Response:
    """``DELETE /me/avatar`` -- drop the CUSTOM avatar only: the resolved
    avatar reverts to the provider's picture (the display-name revert
    contract), the letter round when the provider shipped none."""
    _keys_available()
    service.clear_avatar()
    return apikit.json(_me_doc())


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
    app.add_url_rule(apikit.rule("/me"), "zjs_auth_me_patch", me_patch, methods=["PATCH"])
    app.add_url_rule(apikit.rule("/me/avatar"), "zjs_auth_avatar_serve", avatar_serve, methods=["GET"])
    app.add_url_rule(apikit.rule("/me/avatar"), "zjs_auth_avatar_upload", avatar_upload, methods=["POST"])
    app.add_url_rule(apikit.rule("/me/avatar"), "zjs_auth_avatar_delete", avatar_delete, methods=["DELETE"])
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
