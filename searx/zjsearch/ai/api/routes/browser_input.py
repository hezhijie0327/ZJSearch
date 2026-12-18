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


def _browser_input_view() -> flask.Response:
    payload = http.token_payload(gate=browser_config.ready())
    kind = str(payload.get("type") or "")
    # the takeover is the LEAD session's surface (v2.1 R3B): a subagent
    # session's tab is a read-only mirror -- the human's hands drive the
    # lane the run blocks on
    session_id = str(payload.get("session") or "lead")
    if session_id != "lead":
        return apikit.json({"error": "the takeover drives the lead session only"}, 422)
    if kind == "done":
        session.finish_wait(session_id)
        return apikit.json({"ok": True})
    if kind == "state":
        # the reload rehydration: the browser session outlives the run
        # stream and its frames are volatile (stripped from replay), so a
        # refreshed page pulls the current live frame + countdown once and
        # reattaches to the run stream for the live tail
        try:
            frame = session.state(session_id)
        except session.SessionError as exc:
            return apikit.json({"error": str(exc)}, 502)
        sessions = session.cached_sessions(session_id)
        if frame is not None:
            remaining = session.wait_left(session_id)
            if remaining is not None:
                frame["wait_left"] = remaining
            frame["agent"] = session_id
            sessions[session_id] = frame
        if not sessions:
            return apikit.json({"ok": True, "active": False})
        return apikit.json({"ok": True, "active": True, "frame": frame, "sessions": sessions})
    if kind == "peek":
        # the rail card's MANUAL tab preview: one annotated frame of the
        # requested in-session tab (the model's mirror follows the ACTIVE
        # page; the viewer may look at a page the model parked) --
        # read-only, no switch, the model's lane never notices
        try:
            index = int(payload.get("index"))
        except (TypeError, ValueError):
            return apikit.json({"error": "peek needs an integer tab index"}, 422)
        try:
            return apikit.json({"ok": True, "frame": session.frame(session_id, tab_index=index)})
        except session.SessionError as exc:
            return apikit.json({"error": str(exc)}, 502)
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
        try:
            return apikit.json({"ok": True, "frame": session.frame(session_id)})
        except Exception:  # pylint: disable=broad-exception-caught
            return apikit.json({"ok": True})
    if kind not in ("click", "drag", "wheel", "type", "key", "back", "forward", "reload"):
        return apikit.json({"error": "type must be click / drag / wheel / type / key / back / forward / reload"}, 422)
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
    # every forwarded input returns a FRESH frame: between the model's
    # settlements the takeover would otherwise stare at the stale prior
    # frame (fatally so for back/forward/reload, whose whole effect IS the
    # new page) -- the client overlays it locally until the next wire
    # frame supersedes it.  A failed capture still answers ok (the action
    # ran; the stale frame stays the truth it was).
    try:
        return apikit.json({"ok": True, "frame": session.frame(session_id)})
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("zjsearch_browser_input: post-action frame capture failed", exc_info=True)
        return apikit.json({"ok": True})


def install(app: flask.Flask) -> None:
    """Register the input route; chained from the ``searx.zjsearch.ai``
    package install.  Silent when the built-in browser is not ready."""
    if not browser_config.ready():
        return
    app.add_url_rule(apikit.rule("/browser"), "zjsearch_browser_input", _browser_input_view, methods=["POST"])
