# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``/api/v1`` kit: ONE response shape, ONE permission lane, ONE token gate.

Every route module used to re-declare its own ``flask.jsonify`` + status +
``Cache-Control``, its own admin check and its own page-data HMAC prologue.
The copies drifted: a run route answered ``{"ok": false, "error": ...}``
while its sibling aborted into an HTML page, and half the GETs carried no
cache header at all.  This module is the seam every ``/api/v1`` route
composes:

- :func:`json` -- the payload shape + the no-cache header (the ONE answer
  form; ``cache=""`` opts out for a genuinely cacheable read);
- :func:`require_admin` -- the permission lane (403 safe);
- :func:`require_token` -- the page-data HMAC gate (feature gate -> 404,
  absent/bad token -> 403), returning the parsed JSON body;
- :func:`api_error` -- an abort with a caller-facing detail; the app-level
  HTTPException handler renders ``{"error", "message"}`` for every
  ``/api/`` path (``searx/zjsearch/webapp.py::_api_http_error``).

A new route imports this module and never re-implements the three.  The
caller-facing detail of an abort is safe by construction: ``description``
is a short operator-written phrase, never an exception string.
"""

from __future__ import annotations

import typing as t

import flask

from searx.extended_types import sxng_request

API_PREFIX = "/api/v1"
"""The version this kit serves.  A future v2 is a NEW prefix registered
beside this one -- a shipped version's semantics never change -- and every
module builds its rules through :func:`rule`, so a version move is this
constant plus the registration loop, not a hunt through 30 string
literals."""


def rule(path: str) -> str:
    """One versioned API rule: ``rule("/keys")`` -> ``/api/v1/keys``."""
    return f"{API_PREFIX}{path}"


def json(payload: t.Any, status: int = 200, *, cache: str = "no-cache") -> flask.Response:
    """The ONE ``/api/v1`` answer: a JSON body, its status and the cache
    policy (``no-cache`` unless the caller passes another value)."""
    response = flask.jsonify(payload)
    response.status_code = status
    if cache:
        response.headers["Cache-Control"] = cache
    return response


def api_error(status: int, message: str) -> None:
    """Abort with a caller-facing detail (the global handler turns it into
    ``{"error": "<code_name>", "message": "<message>"}``)."""
    flask.abort(status, description=message)


def require_admin() -> None:
    """The admin lane: 403 for everyone else.  The identity is already
    bound by ``auth.route._before_request`` -- this is permission only."""
    from searx.zjsearch.auth import service  # pylint: disable=import-outside-toplevel

    if not service.is_admin(service.current_account()):
        api_error(403, "admin only")


def require_token(gate: bool = True) -> dict[str, t.Any]:
    """The page-data HMAC gate.  ``gate`` False means the capability does
    not exist on this deployment (404, not 403 -- an unconfigured feature
    must not advertise itself); a missing/bad token answers 403."""
    from searx.zjsearch.ai.core import security  # pylint: disable=import-outside-toplevel

    if not gate:
        api_error(404, "not enabled")
    payload = sxng_request.get_json(silent=True) or {}
    # a GET route cannot ride a JSON body: the header is the body-free lane
    # (the query string would put the token into access logs)
    token = str(payload.get("tk") or "") or str(sxng_request.headers.get("X-ZJ-Token") or "")
    if not security.check_token(token):
        api_error(403, "invalid or expired token")
    return payload


def record_usage(kind: str, model: str | None, usage: dict[str, t.Any] | None) -> None:
    """Best-effort SIDE-MODEL spend: fold one proxy call's usage into the
    account's usage ledger (the same table the store's own embed/rerank
    paths write).  A store-less deployment records nothing, and a ledger
    failure never fails the call -- the model already answered."""
    if not usage:
        return
    from searx.zjsearch.store import config  # pylint: disable=import-outside-toplevel

    if not config.configured():
        return
    from searx.zjsearch.store.services import writes  # pylint: disable=import-outside-toplevel

    try:
        writes.record_usage(kind, model, usage)
    except Exception:  # pylint: disable=broad-exception-caught
        pass
