# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

"""The search route's run machinery: the run host's DRIVER thread
(:py:func:`drive`), the settle-tail work (``SettleTail``) and the
first-subscription response with its 502 contract.  The
``/api/v1/runs`` view only admits a run (search.py); every stream --
research, direct answer and the overview alike -- is the attach
endpoint reading the run handle."""

import itertools
import json
import logging
import time
import typing as t

import flask

from searx.zjsearch.ai.agent import wire
from searx.zjsearch.auth import service as auth_service
from searx.zjsearch.ai.api import http
from searx.zjsearch.ai.runtime import host as run_host
from searx.zjsearch.ai.tasks.search.gates import generate_title, related_questions
from searx.zjsearch.ai.tools.memory import extract_insights

_CONTENT_EVENTS = (
    "open",
    "think",
    "say",
    "answer",
    "calls",
    "call",
    "close",
    "plan",
    "findings",
    "sources",
    "ask",
    "gallery",
    "outline",
    "artifact",
    "section",
)
"""The wire events that carry content (the attach endpoint's first
subscription and the journal-free replay treat them alike)."""

_SPOKE: t.Final = tuple(kind for kind in _CONTENT_EVENTS if kind not in ("open", "close"))
"""The events that prove the LOOP spoke: a text delta, a calls batch, a
plan or ledger snapshot -- everything content-bearing except the entry
bookends themselves (an ``open`` precedes the model call, so it proves
nothing)."""

logger = logging.getLogger(__name__)


class SettleTail:
    """The settle's usage merge (the gates/rerank/decision buckets plus
    the judgments) and the LATE post-settle work (the related fallback
    completion and the memory extraction, both suppressed on an
    ``awaiting`` run).  It runs on the run host's DRIVER thread for every
    run (the merge must happen at the settle's GENERATION point, because
    the executor's usage dicts are only final once the loop is done, and
    a detached client must not cost the late work)."""

    def __init__(  # pylint: disable=too-many-arguments
        self,
        cfg: dict[str, t.Any],
        question: str,
        lang: str,
        account: t.Any = None,
        judgments: list[dict[str, t.Any]] | None = None,
        known_memories_fn: t.Callable[[], list[tuple[str | None, str, str]]] | None = None,
        outline_title: str | None = None,
        clarifications: str = "",
    ):
        self.cfg = cfg
        self.question = question
        # the report's own title (the writer-side outline editor's) -- the
        # title pass's candidate when no fence title rode the answer
        self.outline_title = outline_title or None
        self.lang = lang
        # the run's model-spend ledger (a LIVE object -- the settle reads
        # its buckets after the run's searches have mutated them); the
        # gates' spend rides INSIDE it (the SDK surfaces fold at their
        # capture points), so gates_sum is gone with the list it summed
        self.account = account
        # the judgment ledger (the executor's structured verdicts) -- the
        # settle carries it verbatim so the knowledge base's run meta is
        # the one explainable record of every decision
        self.judgments = judgments if judgments is not None else []
        # the memory extraction's comparison set (id+content pairs -- the
        # ids let a supersession name its target row), resolved LAZILY
        # (the run's own saves land while the loop streams)
        self.known_memories_fn = known_memories_fn
        # the confirmed direction (the clarify answers): the extractor's
        # second input -- the user's preferences surface THERE, never in
        # the report
        self.clarifications = clarifications

    def merged_settle(self, event: dict[str, t.Any]) -> dict[str, t.Any]:
        """The settle with the model-spend buckets folded into its usage:
        ``usage.gates = {input, output, calls}`` (the small LLM
        completions) plus one ``{calls, tokens}`` bucket per non-LLM
        model class from the run's ledger -- GENERIC over the account's
        kinds, so a new model class reaches the wire by recording, with
        zero branches here.  The buckets force the fold too: a transport
        that reports no usage (or a writer that died) must not silently
        drop the cascade's or the judgments' spend."""
        usage = event.get("usage")
        buckets = self.account.buckets() if self.account is not None else {}
        if isinstance(usage, dict) or buckets:
            usage = (
                dict(usage)
                if isinstance(usage, dict)
                else {
                    "input": 0,
                    "output": 0,
                    "thoughts": None,
                    "cached": 0,
                    "cache_write": 0,
                }
            )
            for kind, spend in buckets.items():
                usage[kind] = dict(spend)  # the bucket VERBATIM -- each model class's own shape
            event = {**event, "usage": usage}
        if self.judgments:
            event = {**event, "judgments": self.judgments}
        return event

    def _title_pass(self, answer: str, fence_title: str | None) -> str | None:
        """The thread title's UNIFIED generation path, all three modes:
        the candidate is the WRITER's own fence title (every single-write
        answer carries one) or the report's outline title and stands as
        written; MISSING falls to one small generation completion.
        Fail-open: a dead transport leaves the client's mechanical derive
        standing."""
        candidate = fence_title or self.outline_title
        if candidate:
            # the writer's fence title or the report's own outline title
            # stands as written -- no model judges it
            return candidate
        # ONE RETRY: a failed fallback generation gets a second attempt --
        # a transient transport blip must not leave the thread on its
        # mechanical question fallback when one more small call would name
        # it (the fallback keeps the row honest, but a real title is the
        # product)
        for _attempt in (0, 1):
            try:
                generated = generate_title(
                    self.cfg,
                    self.question,
                    answer,
                    self.lang,
                    self.outline_title,
                    account=self.account,
                )
            except Exception as exc:  # pylint: disable=broad-exception-caught
                logger.debug("zjsearch_ask_search: title generation failed: %r", exc)
                continue
            if generated:
                return generated
        return None

    def late_events(  # pylint: disable=too-many-branches
        self,
        answer: str,
        awaiting: bool,
        related_seen: bool,
        fence_title: str | None = None,
    ) -> t.Iterator[dict[str, t.Any]]:
        """The LATE events after the settle: the TITLE pass (the writer's
        own fence title stands; generate only when it is missing), the
        related fallback and the memory extraction (related/memory
        suppressed on an awaiting run), then the trailing usage event
        with the absolute gates sum."""
        if not awaiting:
            # THE RUN'S TABS GO HOME: the research settled (done / error)
            # -- every strip tab closes (memory recovery; the cookie
            # store and the read texts survive).  An AWAITING run keeps
            # its tabs (the wait_user mirror is the human's surface).
            try:
                # pylint: disable=import-outside-toplevel
                from searx.zjsearch.ai.browser import session as browser_session

                browser_session.close_tabs()
            except Exception:  # pylint: disable=broad-exception-caught
                pass
        if awaiting or not answer:
            return
        title = self._title_pass(answer, fence_title)
        if title:
            yield {"e": "title", "text": title}
        if not related_seen:
            # the post-settle fallback: the small completion generates the
            # follow-up suggestions the writer's fence skipped (it can
            # think for the better part of a minute -- that is why the
            # fence is the fast path and this trails the settle)
            try:
                found = related_questions(self.cfg, self.question, answer, self.lang, account=self.account)
            except Exception as exc:  # pylint: disable=broad-except
                logger.warning("zjsearch_ask_search: related fallback failed: %r", exc)
                found = []
            if found:
                yield {"e": "related", "items": found}
        try:
            known_rows = self.known_memories_fn() if self.known_memories_fn else []
            events, tags = extract_insights(
                self.cfg,
                self.question,
                answer,
                known=[content for _rid, content, _kind in known_rows],
                known_ids=[rid for rid, _content, _kind in known_rows],
                clarifications=self.clarifications,
                account=self.account,
            )
            # the v2 memory events (op + kind/id/content/state) fly as-is:
            # the client's fold executes each op against its store
            for event in events:
                yield {"e": "memory", **event}
            if tags:
                # the tag graph's semantic layer: the client parks these on
                # the run, its settle writes them into the projections
                yield {"e": "tags", "items": tags}
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("zjsearch_ask_search: memory extraction failed: %r", exc)
        # the trailing completions' spend is already in the ledger (the
        # gates bucket -- the SDK surfaces fold it at the capture
        # points); the late usage event re-publishes the absolute totals
        # (idempotent -- the client sets it), so the WHOLE flow stays
        # accounted
        gates = self.account.spend("gates") if self.account is not None else {}
        if gates.get("calls"):
            yield {"e": "usage", "gates": gates}


class _PhaseMarks:  # pylint: disable=too-few-public-methods
    """The driver's phase marks, cut into the settle's ``timing``:
    ``startup_ms`` (the request's arrival to the first entry -- the
    pre-flight, the store recall and the driver start), ``research_ms``
    (the first entry to the write entry) and ``write_ms`` (the write
    entry to the settle).  A leg the run never reached stays ``None`` (a
    stop skips the writer).  A run's latency budget used to be assembled
    by hand from event timestamps; it now rides the settle itself, and
    the store's event log keeps it."""

    def __init__(self, started_at: float | None) -> None:
        self.started_at = started_at
        self.open_at: float | None = None
        self.write_at: float | None = None
        self.startup_ms: int | None = None

    def note(self, event: dict[str, t.Any]) -> None:
        """Record an ``open`` event: the first entry of all, then the write entry."""
        if event.get("e") != "open":
            return
        now = time.monotonic()
        if self.open_at is None:
            self.open_at = now
            if self.started_at:
                self.startup_ms = int(time.time() * 1000.0 - self.started_at)
        if event.get("kind") == "write" and self.write_at is None:
            self.write_at = now

    def timing(self) -> dict[str, t.Any]:
        now = time.monotonic()
        return {
            "startup_ms": self.startup_ms,
            "research_ms": (
                int((self.write_at - self.open_at) * 1000)
                if self.open_at is not None and self.write_at is not None
                else None
            ),
            "write_ms": int((now - self.write_at) * 1000) if self.write_at is not None else None,
        }


RunSource: t.TypeAlias = tuple[
    t.Callable[
        [bool],
        tuple[
            t.Iterator[dict[str, t.Any]],
            "SettleTail",
            list[dict[str, t.Any]] | None,
            t.Any,
        ],
    ],
    t.Callable[[], bool],
]
"""What the route hands the driver: ``(open_run, has_images)``.
``open_run(degraded)`` builds the run ON THE DRIVER THREAD -- the store
recall, the attachment parsing, the tool surface, the loop and its
settle tail -- and returns ``(events, tail, preamble, projection)``; a
``degraded`` build carries no images.  ``has_images()`` says whether the
run carried pictures."""


def _hold_until_alive(events: t.Iterator[dict[str, t.Any]], held: list[dict[str, t.Any]]) -> str:
    """Pull events into ``held`` until the loop proves alive and return the
    failure text when it did not ("" while alive).

    Alive means the loop relayed something of its own: a text delta, a
    calls batch, a snapshot -- or settled without error.  Two deaths are
    told apart BEFORE anything is published, so a rebuild leaves no seam:
    the run settled as an error before any content (the attach endpoint's
    502 once it is published), or the FIRST research entry closed without
    ever speaking -- the transport rejected the turn before its first
    token (a vision-less gateway on a multimodal request).  A later entry
    dying is ordinary: the writer answers from the gathered material.
    The caller decides whether a text-only rebuild is due (only a run that
    carried images rebuilds); otherwise ``held`` is published as it is."""
    opened = ""
    while True:
        try:
            event = next(events)
        except StopIteration:
            return "the run ended without a settle event"
        held.append(event)
        kind = str(event.get("e") or "")
        if kind == "open":
            opened = str(event.get("kind") or "")
            continue
        if kind == "close":
            if opened == "research" and "first_ms" not in event:
                return "the first turn ended without any output"
            opened = ""
            continue
        if kind == "settle":
            if str(event.get("status") or "") == "error":
                return str(event.get("halt") or "upstream returned an empty stream")
            return ""
        if kind in _SPOKE:
            return ""


def drive(  # pylint: disable=too-many-branches,too-many-locals
    handle: run_host.RunHandle,
    source: RunSource,
    account: str = "",
    started_at: float | None = None,
) -> None:
    """The run host's DRIVER thread: build the run (on THIS thread -- the
    202 already went out), then pull its wire events into the run handle.
    The settle's usage merges AT GENERATION (the executor's live usage
    dicts are final by then) and the LATE work runs right after -- a
    detached client costs neither.  Nothing is published before the loop
    has spoken (:py:func:`_hold_until_alive`): a run that dies before that
    is rebuilt text-only once when it carried images (the transport
    rejected the multimodal turn), under the SAME run key and without a
    seam; without images the held events are published as they are -- an
    early error settle is what a first subscriber sees.  The driver owns
    the handle's lifecycle: its finally
    marks the handle finished so every subscriber drains and exits, and a
    driver that dies without a settle publishes a synthetic one (no
    subscriber hangs).  ``projection`` is the server-side store writer: it
    consumes the same events, so the run settles with or without a
    returning client.  ``account`` is the submitter's identity captured at
    request time -- the contextvar lives per thread, so the driver
    re-binds it before anything feeds the store.  ``started_at`` is the
    request's arrival (epoch ms): with the phase marks the driver keeps
    while relaying, it cuts the settle's ``timing``."""

    if account:
        auth_service.set_account(account)

    open_run, has_images = source
    events, tail, preamble, projection = open_run(False)
    held: list[dict[str, t.Any]] = []
    if _hold_until_alive(events, held) and has_images():
        # THE MULTIMODAL RETRY: the transport rejected the run before the
        # loop spoke (a text-only model, a vision-less gateway) -- the
        # WHOLE run is rebuilt without the pictures; the question itself
        # never needed them to be answerable.  Nothing of the dead attempt
        # was published.
        if projection is not None:
            projection.abandon()
        logger.warning(
            "zjsearch_ask_search: the run was rejected before the loop spoke -- retrying text-only without the images"
        )
        events, tail, preamble, projection = open_run(True)
        held = []

    def project(event: dict[str, t.Any]) -> None:
        if projection is None:
            return
        try:
            projection.feed(event, handle.last_seq)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch_ask_search: the store projection failed", exc_info=True)

    answer_parts: list[str] = []
    awaiting = False
    related_seen = False
    fence_title: str | None = None
    # the phase marks the settle's ``timing`` is cut from
    marks = _PhaseMarks(started_at)
    try:
        for event in preamble or []:
            handle.publish(event)
            project(event)
        for event in itertools.chain(held, events):
            kind = event.get("e")
            marks.note(event)
            if kind == "answer" or (kind == "section" and not event.get("think")):
                answer_parts.append(str(event.get("t") or ""))
            elif kind == "ask":
                awaiting = True
            elif kind == "related":
                related_seen = True
            elif kind == "title":
                fence_title = str(event.get("text") or "").strip()[:60] or None
            if kind == "settle":
                merged = {**tail.merged_settle(event), "timing": marks.timing()}
                handle.publish(merged)
                project(merged)
                for late in tail.late_events("".join(answer_parts).strip(), awaiting, related_seen, fence_title):
                    handle.publish(late)
                    project(late)
                return
            handle.publish(event)
            project(event)
        synthetic = wire.settle("error", halt="the run ended without a settle event")
        handle.publish(synthetic)
        project(synthetic)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(
            "zjsearch_ask_search: the run driver failed: %s: %s",
            type(exc).__name__,
            str(exc)[:300],
        )
        logger.warning("zjsearch_ask_search: driver traceback", exc_info=True)
        logger.warning(
            "zjsearch_ask_search: last event repr: %s",
            repr(locals().get("event"))[:400],
        )
        try:
            synthetic = wire.settle("error", halt=f"the run driver failed: {exc}")
            handle.publish(synthetic)
            project(synthetic)
        except Exception:  # pylint: disable=broad-exception-caught
            pass
    finally:
        if projection is not None:
            try:
                projection.finalize()
            except Exception:  # pylint: disable=broad-exception-caught
                logger.warning("zjsearch_ask_search: the projection finalize failed", exc_info=True)
        handle.finish()


def _prime(handle: run_host.RunHandle, sub: run_host.Subscription) -> tuple[list[str], list[str], str]:
    """Pull events until the upstream proves alive: ``(primed, pending,
    verdict)`` -- the lines up to and including the proof, the batch tail
    the content check stopped in front of, and ``"alive"`` or the failure
    text.  Consumes from ONE flattened queue -- the backlog first (the
    events published before the attach), then the live pulls -- and NEVER
    discards a pulled line."""
    primed: list[str] = []
    pending: list[str] = list(sub.backlog)
    verdict = ""
    deadline = time.monotonic() + 300.0
    while not verdict:
        if pending:
            line = pending.pop(0)
        else:
            lines = handle.pull(sub, 0.5)
            if not lines:
                if sub.overflowed:
                    # the reader could not keep up before the first content
                    # event: the response opens and ends at once, and the
                    # client's reattach ladder resubscribes (the host
                    # buffer still holds every line)
                    verdict = "alive"
                    break
                if handle.finished:
                    # the driver finished without any event at all -- a run
                    # that died before its first token
                    verdict = "upstream returned an empty stream"
                    break
                if time.monotonic() > deadline:
                    verdict = "the run produced no content in time"
                continue
            pending = lines
            continue
        primed.append(line)
        event = json.loads(line)
        kind = str(event.get("e") or "")
        if kind == "settle":
            if str(event.get("status") or "") == "error":
                verdict = str(event.get("halt") or "upstream returned an empty stream")
            else:
                # settled before any content event (an awaiting /
                # error-free empty run): the tail still streams
                verdict = "alive"
            break
        if kind in _CONTENT_EVENTS:
            verdict = "alive"
            break
        if time.monotonic() > deadline:
            verdict = "the run produced no content in time"
    return primed, pending, verdict


def hosted_response(handle: run_host.RunHandle) -> flask.Response:
    """A run's FIRST subscription, from the run handle: prime from the
    subscription (a run that died before its first content event still
    answers the plain-text 502), then stream the same subscription to the
    end.  The attach endpoint serves it for ``after_seq == 0``; every
    later attach (a dropped connection, a background tab's kick) reads
    ``handle.stream(after_seq)`` -- the SAME run, never a restart."""
    sub = handle.subscribe(0)
    primed, pending, verdict = _prime(handle, sub)
    if verdict != "alive":
        handle.unsubscribe(sub)
        return http.upstream_error_response("error", verdict)

    def rest() -> t.Iterator[str]:
        try:
            # every drain leaves as ONE chunk: an NDJSON reader never sees
            # chunk boundaries, and one socket write per batch replaces one
            # per line (a write turn streams ~250 deltas a second)
            if primed:
                yield "".join(primed)
            # the batch tail the content check stopped in front of: pulled
            # out of the subscription already, so the loop below can never
            # re-receive it -- dropping it here lost every event published
            # back-to-back with the trigger line (the plan snapshot rode
            # the same 0.5s batch as the open)
            if pending:
                yield "".join(pending)
            quiet = 0.0
            while True:
                lines = handle.pull(sub)
                if lines:
                    quiet = 0.0
                    yield "".join(lines)
                    continue
                if sub.overflowed:
                    # dropped as a stalled reader: the stream ends here and
                    # the client reattaches from its last seen seq
                    logger.info(
                        "zjsearch_ask_search: dropped a stalled subscriber on run %s",
                        handle.key[:8],
                    )
                    return
                if handle.finished:
                    return
                quiet += run_host.POLL_SLICE
                if quiet >= run_host.HEARTBEAT_S:
                    quiet = 0.0
                    yield handle.heartbeat()
        finally:
            handle.unsubscribe(sub)

    response = http.streaming_response(rest(), "application/x-ndjson")
    response.headers["X-Zjs-Run-Id"] = handle.key
    return response
