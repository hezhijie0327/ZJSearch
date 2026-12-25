# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run host's live channels: ``POST /api/v1/runs/<run_key>/stream`` (the
REATTACH endpoint -- replay a run's event buffer after ``after_seq`` and
follow the live tail; the SAME run, never a restart), ``POST
/api/v1/runs/<run_key>/control`` (the inbound control plane -- stop /
steer / preempt / wrap / template / shape), ``POST /api/v1/runs/<run_key>/keepalive``
(the backgrounded tab's heartbeat -- the detach grace counts from the
last beat, so a living tab whose fetch the OS dropped keeps its run
alive), ``POST /api/v1/runs/<run_key>/journal`` (the LATE COLLECTOR -- a
settled run's durable shadow: the journaled wire lines after
``after_seq``, serving windows the host's memory buffers cannot --
beyond the terminal TTL and across process restarts).
These are the
stack's client-to-server live channels beside the browser takeover
input: the run's NDJSON stays one-way server-to-client, these are the
upstream lanes.

The ``attach`` stream ends when the driver finishes -- the settle AND
the late tail (related/memory/usage) flow through, so a reattaching
client sees exactly what a first-connection client would have.  The
``journal`` stream ends after its stored lines -- the run is OVER; the
settle rides inside them.
"""

import json
import logging
import sqlite3
import typing as t

import flask

from searx.zjsearch import apikit
from searx.zjsearch.ai.api import http
from searx.zjsearch.ai.llm import config as llm_config
from searx.zjsearch.ai.runtime import host as run_host
from searx.zjsearch.ai.runtime import journal as run_journal
from searx.zjsearch.auth import service as auth_service
from searx.zjsearch.ai.api.routes.search_stream import hosted_response
from searx.zjsearch.ai.runtime.profile import enabled

logger = logging.getLogger(__name__)


_MAX_TEXT = 2000
"""One steering message's character budget."""

_SHAPE_STEER: dict[str, str] = {
    # the shape flip's canonical steer notice (server-worded, English-only:
    # it steers the RESEARCHER's remaining rounds -- the model's REPLY
    # language is the language_directive's job, never a per-locale string
    # table): slide-ready points vs narrative evidence; the gathered
    # material itself need not be redone
    "deck": "The output format switched to a presentation deck: for any remaining"
    " research, favor slide-ready points, numeric comparisons and chart-able"
    " material; gathered material need not be redone.",
    "report": "The output format switched to a written report: for any remaining"
    " research, favor narrative evidence -- argument chains, mechanisms and"
    " cause-effect material; gathered material need not be redone.",
    "direct": "The reader took the run back to the direct answer: the deliverable"
    " outline was withdrawn and the final answer will be written as one piece"
    " -- keep researching as usual; gathered material need not be redone.",
}


def _gate() -> bool:
    return enabled() and llm_config.configured(llm_config.llm_cfg())


def _attach_view(run_key: str) -> t.Any:
    payload = http.token_payload(gate=_gate())
    handle = run_host.get(run_key)
    if handle is None:
        # an unknown (or TTL-swept) run: the client falls back to the
        # knowledge base's replay -- the storage question it always was
        flask.abort(404, description="unknown run")
    try:
        after_seq = min(abs(int(payload.get("after_seq"))), 1_000_000)
    except (TypeError, ValueError):
        after_seq = 0
    if after_seq <= 0:
        # THE FIRST SUBSCRIPTION (the client's own stream after the 202):
        # primed, so a run that died before its first content event is the
        # plain-text 502 JSON here -- the admission itself never waits
        return hosted_response(handle)
    # every later attach (a dropped connection, a background tab's kick)
    # replays from the cursor and runs to the end
    return http.streaming_response(handle.stream(after_seq), "application/x-ndjson")


def _control_view(run_key: str) -> t.Any:
    payload = http.token_payload(gate=_gate())
    handle = run_host.get(run_key)
    if handle is None:
        flask.abort(404, description="unknown run")
    action = str(payload.get("action") or "")
    error = ""
    if action == "state":
        # the reload rehydration: pending steer queue / template / shape
        return apikit.json({"ok": True, **handle.control_state()})
    if action == "stop":
        handle.control.stop()
        # unblock a wait_user window immediately: the stop directive ends
        # the research at the next boundary, and the human's operation
        # window must not hold the run hostage for its remaining countdown
        try:
            from searx.zjsearch.ai.browser import session as browser_session  # pylint: disable=import-outside-toplevel

            browser_session.finish_wait()
        except Exception:  # pylint: disable=broad-exception-caught
            pass
    elif action in ("steer", "preempt"):
        text = str(payload.get("text") or "").strip()
        if not text:
            error = "text is required"
        elif not handle.control.steer(text[:_MAX_TEXT], preempt=action == "preempt"):
            error = "the steer queue is full"
    elif action == "wrap":
        # the graceful end (wrap-up): the run finishes its round, then
        # walks into the writer with the material gathered -- the same
        # halt the detach grace uses
        handle.wrap()
    elif action == "template":
        # the rail's output-structure control: ONE pending template the
        # write boundary consumes -- the synthesizer re-mints the outline
        # from it before the first section streams (writer-not-started only
        # by construction: the control carries nothing once the write phase
        # owns the loop, and a consumed slot is a no-op).  An ABSENT
        # template payload CLEARS a previous pick (the unified two-step
        # picker's free options withdraw the template and re-open the
        # free outline).
        from searx.zjsearch.ai.tasks.report import outline as report_outline

        if payload.get("template") is None:
            handle.control.clear_template()
        else:
            template = report_outline.parse_template(payload.get("template"))
            if template is None:
                error = "template payload failed validation"
            else:
                handle.control.set_template(template)
    elif action == "shape":
        # the rail's output-structure SHAPE flip (report|deck|direct), TWO
        # lanes one action: the pending shape rebinds the synthesizer's
        # dialect at the write boundary, and -- the same moment -- a
        # canonical steer notice joins the guide queue so the RESEARCHER
        # adapts its remaining rounds (slide-ready points / narrative
        # evidence).  Latest flip wins; a no-op flip (same pending shape)
        # does not burn a guide slot.  "direct" is the back-to-the-plain-
        # answer pick: every pending deliverable signal withdraws (the
        # template lane AND the shape lane) and the boundary's direct
        # intent outranks the model's minted flip skeleton -- the route
        # outline too (the pick is temporal on EVERY run: the structure
        # the request brought is withdrawn exactly like the model's minted
        # skeleton; a template picked after it re-mints, a flip after it
        # loses to the pending direct).
        shape = str(payload.get("shape") or "")
        if shape == "direct":
            handle.control.clear_template()
            if handle.control.set_shape("direct"):
                # best-effort: a full guide queue must not block the
                # pick -- the boundary honors the pending intent either
                # way.  The meta is the STRUCTURED half of the notice:
                # the drained steer event carries shape="direct", which
                # is what lets the client fold the run's output-shape
                # state back to the plain depth (replay-stable)
                handle.control.steer(_SHAPE_STEER["direct"], preempt=False, meta={"shape": "direct"})
        elif shape not in ("report", "deck"):
            error = "shape must be report / deck / direct"
        elif handle.control.set_shape(shape):
            # best-effort: a full guide queue must not block the flip --
            # the write boundary honors the pending shape either way
            handle.control.steer(_SHAPE_STEER[shape], preempt=False)
    elif action == "reorder":
        # the steer chips' drag order: permute the guide lane so the head
        # lands at the next boundary first.  The endpoint validates the
        # client's view against the LIVE queue (a steer drained or a chip
        # retracted mid-drag answers 409 -- the caller keeps its own
        # order; the next wire steer step resyncs the chips anyway).
        texts = [str(text) for text in (payload.get("texts") or []) if str(text).strip()]
        if not handle.control.reorder(texts):
            flask.abort(409, description="stale queue view")
    elif action == "retract":
        # withdraw a pending steer BEFORE it drains (the chip's dismiss).
        # Already-drained items are a benign no-op (removed=False) -- the
        # chip is retired client-side either way when the call succeeds.
        text = str(payload.get("text") or "").strip()
        if not text:
            error = "text is required"
        else:
            removed = handle.control.retract(text[:_MAX_TEXT])
            return apikit.json({"ok": True, "removed": removed})
    else:
        error = "action must be state / stop / steer / preempt / retract / wrap / template / shape / reorder"
    if error:
        flask.abort(422, description=error)
    return apikit.json({"ok": True})


def _keepalive_view(run_key: str) -> t.Any:
    """The backgrounded tab's heartbeat (the worker beats even when the
    window's timers are throttled): the detach clock restarts, so a run
    whose fetch the OS dropped in a LIVING tab keeps streaming to its
    buffer until the user returns -- a closed tab stops beating and the
    grace wrap takes over as before."""
    http.token_payload(gate=_gate())
    handle = run_host.get(run_key)
    if handle is None:
        flask.abort(404, description="unknown run")
    alive = handle.touch()
    return apikit.json({"ok": True, "alive": alive})


def _journal_view(run_key: str = "") -> t.Any:
    """The late collector: a settled run's JOURNALED wire lines after
    ``after_seq``, NDJSON, then the stream ends -- the run is over, the
    settle rides inside the replay.  Addressed EITHER by ``run_key``
    (the starting client's reattach handle) OR by ``thread`` -- the uuid
    in the url -- for a reloaded page whose LOCAL store came up empty:
    the thread index resolves the run, and the response's FIRST line is
    the run's metadata (``{"journal": {run_key, q, mode, run_no}}``) so
    the client can seed the timeline it is about to replay (the ordinal
    labels the replayed run truthfully -- the thread's LATEST run, not
    always run 1).  An unknown or
    expired journal is the storage question it always was (404 -- the
    client keeps its local interrupted state and the continue path)."""
    payload = http.token_payload(gate=_gate())
    meta: dict[str, t.Any] | None = None
    if not run_key:
        thread = str(payload.get("thread") or "").strip()[:64]
        if not thread:
            flask.abort(404, description="thread is required")
        # FAIL-OPEN: a broken journal IS the unknown journal -- 404, the
        # client keeps its local interrupted state and the continue path.
        try:
            found = run_journal.journal().latest_for_thread(auth_service.current_account(), thread)
        except sqlite3.Error:
            logger.warning("zjsearch run host: journal thread lookup failed", exc_info=True)
            found = None
        if found is None:
            flask.abort(404, description="journal entry not found")
        run_key, q, mode, run_no = found
        meta = {"journal": {"run_key": run_key, "thread": thread, "q": q, "mode": mode, "run_no": run_no}}
    try:
        after_seq = min(abs(int(payload.get("after_seq"))), 1_000_000)
    except (TypeError, ValueError):
        after_seq = 0
    try:
        lines = run_journal.journal().tail(run_key, after_seq)
    except sqlite3.Error:
        logger.warning("zjsearch run host: journal replay failed", exc_info=True)
        lines = []
    if not lines:
        flask.abort(404, description="journal entry not found")
    if meta is not None:
        lines = [json.dumps(meta, ensure_ascii=False) + "\n", *lines]
    return http.streaming_response(iter(lines), "application/x-ndjson")


def install(app: flask.Flask) -> None:
    """Register the run host's channels; silent unless AI search itself
    is enabled and fully configured (the same gate as the search route --
    these channels exist to serve its runs)."""
    if not _gate():
        return
    # every live channel carries the HMAC token in the BODY (a token in a
    # query string lands in access logs), so the method stays POST on all
    # four -- the path names the run, the body names the operation
    app.add_url_rule(apikit.rule("/runs/<run_key>/stream"), "zjsearch_run_stream", _attach_view, methods=["POST"])
    app.add_url_rule(apikit.rule("/runs/<run_key>/control"), "zjsearch_run_control", _control_view, methods=["POST"])
    app.add_url_rule(
        apikit.rule("/runs/<run_key>/keepalive"), "zjsearch_run_keepalive", _keepalive_view, methods=["POST"]
    )
    app.add_url_rule(apikit.rule("/runs/<run_key>/journal"), "zjsearch_run_journal", _journal_view, methods=["POST"])
    # a run key is unknown to a reloaded page: the journal's thread
    # fallback needs an address that carries no key at all
    app.add_url_rule(apikit.rule("/runs/journal"), "zjsearch_run_journal_thread", _journal_view, methods=["POST"])
