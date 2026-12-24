# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``POST /api/v1/browser`` endpoint: the Lightbox
takeover's input forwarding -- the user's clicks/wheel/keys on the live
mirror land here and are executed on the interactive session's page
(viewport-space coordinates; the SSRF gate already guards any navigation
these inputs trigger, model actions and user actions share it).  Its
``state`` op is the resume counterpart: the browser session outlives
the run stream, so a reloaded page pulls the current frame + wait
window without needing a live wire frame.  The stack's first
client-to-server live channel: the run's NDJSON stays one-way
server-to-client."""

import logging

import flask

from searx.zjsearch import apikit
from searx.zjsearch.ai.api import http
from searx.zjsearch.ai.browser import config as browser_config
from searx.zjsearch.ai.browser import session

logger = logging.getLogger(__name__)

_MAX_TEXT = 500
"""One forwarded typing's character budget -- the keyboard bar sends
short field fills, not essays."""


def _fresh_frame(session_id: str) -> flask.Response:
    """The post-action frame every mutating op answers: between the
    model's settlements the takeover would otherwise stare at the stale
    prior frame (fatally so for navigation / tab switches / back-forward-
    reload, whose whole effect IS the new page) -- the client overlays it
    locally until the next wire frame supersedes it.  A failed capture
    still answers ok (the action ran; the stale frame stays the truth)."""
    try:
        return apikit.json({"ok": True, "frame": session.frame(session_id)})
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("zjsearch_browser_input: post-action frame capture failed", exc_info=True)
        return apikit.json({"ok": True})


def _browser_input_view() -> flask.Response:
    payload = http.token_payload(gate=browser_config.ready())
    kind = str(payload.get("type") or "")
    # EVERY live session is directly controllable -- the lead and each
    # delegating subagent's keyed session alike (the user's hands may
    # drive any page the browser holds, wait window or not)
    session_id = str(payload.get("session") or "lead")[:64]
    if kind == "done":
        session.finish_wait(session_id)
        return apikit.json({"ok": True})
    if kind == "state":
        # the reload rehydration: the browser session outlives the run
        # stream and its frames are volatile (stripped from replay), so a
        # refreshed page pulls the current live frame + countdown once and
        # reattaches to the run stream for the live tail
        sessions = session.cached_sessions(session_id)
        try:
            frame = session.state(session_id)
        except session.SessionError:
            # a busy session (lock timeout while the model drives a page) is
            # a normal transient state on this read-only status poll -- never
            # a 502 gateway error that spams the browser's console
            return apikit.json({"ok": True, "active": session.live(session_id), "sessions": sessions})
        if frame is not None:
            remaining = session.wait_left(session_id)
            if remaining is not None:
                frame["wait_left"] = remaining
            frame["agent"] = session_id
            sessions[session_id] = frame
        if not sessions:
            return apikit.json({"ok": True, "active": False})
        return apikit.json({"ok": True, "active": True, "frame": frame, "sessions": sessions})
    if not session.live(session_id):
        return apikit.json({"error": "no live browser session"}, 422)
    if kind == "close_tab":
        # the viewer's manual tab close from the strip: the tab leaves the
        # session (the model's next tab list / index read sees the updated
        # strip -- indices shift, its recipes re-list); the ACTIVE tab's
        # close activates its neighbour and the fresh frame follows
        try:
            index = int(payload.get("index"))
        except (TypeError, ValueError):
            return apikit.json({"error": "close_tab needs an integer tab index"}, 422)
        try:
            session.tab_close(session_id, index)
        except session.SessionError as exc:
            return apikit.json({"error": str(exc)}, 502)
        return _fresh_frame(session_id)
    if kind == "switch_tab":
        # the viewer's tab switch: the clicked in-session page becomes the
        # ACTIVE page (same semantics as the model's tab switch) so the
        # user can directly operate any page the session holds
        try:
            index = int(payload.get("index"))
        except (TypeError, ValueError):
            return apikit.json({"error": "switch_tab needs an integer tab index"}, 422)
        try:
            session.tab_switch(session_id, index)
        except session.SessionError as exc:
            return apikit.json({"error": str(exc)}, 502)
        return _fresh_frame(session_id)
    if kind == "navigate":
        # the user's address-bar navigation: the same public-url guard the
        # model's open lane runs, then the browser session's own open
        from searx.zjsearch.ai.tools.browse.service import (  # pylint: disable=import-outside-toplevel
            _guard_open_url,
        )

        try:
            url = _guard_open_url(str(payload.get("url") or "")[:2000])
        except session.SessionError as exc:
            return apikit.json({"error": str(exc)}, 422)
        try:
            session.open_url(session_id, url)
        except session.SessionError as exc:
            return apikit.json({"error": str(exc)}, 502)
        return _fresh_frame(session_id)
    if kind not in ("click", "drag", "wheel", "type", "key", "back", "forward", "reload"):
        return apikit.json(
            {
                "error": "type must be click / drag / wheel / type / key / back / forward / reload"
                " / navigate / switch_tab / close_tab"
            },
            422,
        )
    try:
        session.session_input(
            session_id,
            kind,
            x=int(payload.get("x") or 0),
            y=int(payload.get("y") or 0),
            delta_y=int(payload.get("deltaY") or 0),
            delta_x=int(payload.get("deltaX") or 0),
            text=str(payload.get("text") or "")[:_MAX_TEXT],
            key=str(payload.get("key") or "")[:24],
            x2=int(payload.get("x2") or 0),
            y2=int(payload.get("y2") or 0),
        )
    except session.SessionError as exc:
        return apikit.json({"error": str(exc)}, 502)
    return _fresh_frame(session_id)


def install(app: flask.Flask) -> None:
    """Register the input route; chained from the ``searx.zjsearch.ai``
    package install.  Silent when the built-in browser is not ready."""
    if not browser_config.ready():
        return
    app.add_url_rule(apikit.rule("/browser"), "zjsearch_browser_input", _browser_input_view, methods=["POST"])
