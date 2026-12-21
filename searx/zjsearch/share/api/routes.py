# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The share feature's HTTP edge.

Two lanes with different credentials:

- ``/api/v1/shares`` -- the OWNER's management surface (create / list /
  revoke), the standard prologue: the account rides the session cookie
  (bound by ``auth.route``'s before_request) and the page-data HMAC token
  gates the call;
- ``/s/<token>`` -- the PUBLIC lane: GET renders the read-only shell and
  POST answers the thread's live replay payload.  The token IS the
  credential here -- no account, no HMAC gate; the path stays outside
  ``auth.route``'s authenticated lanes via the ``/s/`` public prefix.  The
  page always renders (an invalid token 404s at the content POST, where
  the client turns it into the share's own not-found face), so the boot
  skeleton never lies about a link that only the content check can judge.
"""

from __future__ import annotations

import time
import typing as t

import flask

from searx.extended_types import sxng_request
from searx.zjsearch import apikit
from searx.zjsearch.share import config, service

THEME = "zjsearch"


def capability() -> dict[str, t.Any] | None:
    """The page-data ``share`` payload: the HMAC token the thread page's
    dialog needs; ``None`` hides the share entry point."""
    if not config.available():
        return None
    from searx.zjsearch.ai.core import security  # pylint: disable=import-outside-toplevel,cyclic-import

    return {"tk": security.issue_token()}


def _parse_expires(payload: dict[str, t.Any]) -> float | None:
    expires = payload.get("expiresAt")
    if expires is None:
        return None
    try:
        expires_at = float(expires)
    except (TypeError, ValueError):
        apikit.api_error(422, "expiresAt must be an epoch timestamp or null")
    if expires_at <= time.time():
        apikit.api_error(422, "expiresAt must be in the future")
    return expires_at


def _view_create() -> flask.Response:
    payload = apikit.require_token(config.available())
    thread_id = str(payload.get("threadId") or "")
    if not thread_id:
        apikit.api_error(422, "threadId is required")
    try:
        share = service.create(thread_id, _parse_expires(payload))
    except LookupError:
        apikit.api_error(404, "thread not found")
    except ValueError:
        apikit.api_error(422, "too many shares for this thread")
    return apikit.json({"share": share})


def _view_list() -> flask.Response:
    apikit.require_token(config.available())
    thread_id = str(sxng_request.args.get("threadId") or "")
    if not thread_id:
        apikit.api_error(422, "threadId is required")
    return apikit.json({"shares": service.list_for(thread_id)})


def _view_revoke(share_id: str) -> flask.Response:
    apikit.require_token(config.available())
    if not service.revoke(share_id):
        apikit.api_error(404, "share not found")
    return apikit.json({"ok": True})


def _share_page(token: str) -> flask.Response:
    if sxng_request.preferences.get_value("theme") != THEME:
        flask.abort(404)
    from searx import webapp  # pylint: disable=import-outside-toplevel,cyclic-import

    return webapp.render("share.html", share_token=token)


def _share_content(token: str) -> flask.Response:
    content = service.load_content(token or "")
    if content is None:
        # the JSON face (NOT api_error: the one-JSON-shape handler only
        # covers /api/ paths, an abort here would answer the HTML 404
        # document); the client maps any failure to its not-found page
        return apikit.json({"error": "share_not_found", "message": "share link is invalid or expired"}, 404)
    return apikit.json(content)


def install(app: flask.Flask) -> None:
    if not config.available():
        return
    app.add_url_rule(apikit.rule("/shares"), "zjsearch_share_create", _view_create, methods=["POST"])
    app.add_url_rule(apikit.rule("/shares"), "zjsearch_shares_list", _view_list, methods=["GET"])
    app.add_url_rule(
        apikit.rule("/shares/<share_id>"), "zjsearch_share_revoke", _view_revoke, methods=["DELETE"]
    )
    app.add_url_rule("/s/<token>", "zjs_share_page", _share_page, methods=["GET"])
    app.add_url_rule("/s/<token>", "zjs_share_content", _share_content, methods=["POST"])
