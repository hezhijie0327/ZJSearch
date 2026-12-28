# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The agent loop: one run's phase machine over any :class:`llm.sdk` surfaces
transport.

Phases: RESEARCH (tool turns; the model decides how many calls one turn
carries, the executor runs them in parallel) -- with the ``ask_user``
escape hatch as a first-class turn outcome and ``direct_answer`` as the
no-research exit (a solo call submits the answer itself: the WRITE phase
then streams that text and no writer call is made) -- then WRITE (a
fresh completion writes the reader-facing answer from the gathered
material; Vane's researcher/writer split: the researcher's prose is
structurally unable to leak into the answer).  Zero-tool callers (AI
Overview) get a single WRITE phase whose stream IS the answer.

The loop YIELDS WIRE EVENTS (see :mod:`agent.wire` -- the closed
timeline-op set).  Every delta carries its entry id and channel
(``think`` / ``say`` / ``answer``): the client appends, it never
reconstructs.  Exactly one ``settle`` event terminates the run; only
``related`` / ``memory`` may follow it.

Preserved semantics (ported from the former agent loop): the channel
doctrine (reasoning relayed for the timeline is NEVER the answer -- a
turn that answered in its reasoning channel only fails the run loudly),
transport health timeouts (connect+first-token and per-event idle -- NOT
research limits, the user's stop button is the control), the
stall-detector termination (``round_progress`` returns the halt message
plus its machine ``halt_reason``; ``max_rounds`` is only a safety
ceiling), the tool-call loop guard (a round repeating the previous
round's exact calls is warned once, then ends the research -- deer-flow's
LoopDetectionMiddleware against the stall detector's blind spot: identical
calls make round PROGRESS while learning nothing), the writer's
empty-stream single retry (a reasoning-only writer is NOT retried -- the
identical request would repeat the misroute), and the mid-research
transport-blip recovery (the writer still answers from what was gathered).
"""

import asyncio
import concurrent.futures
import inspect
import json
import logging
import time
import typing as t

from searx.zjsearch.ai.agent.tally import Tally

from searx.network.client import get_loop
from searx.zjsearch.ai.agent import compact
from searx.zjsearch.ai.llm.streaming import LlmStream

from . import echo, fences, wire
from .executor import TOOL_RESULTS

logger = logging.getLogger(__name__)

FIRST_EVENT_TIMEOUT = 135.0
"""Budget for connect + first token of a turn.  A transport health guard
against dead upstreams -- NOT a research limit."""

IDLE_TIMEOUT = 125.0
"""Per-event queue budget while a turn streams."""

_RESEARCH = "research"
_WRITE = "write"

_STOP_HALT = "stopped_by_user"
"""The user stop's settle halt: the run does NOT walk into the writer --
stopping means stopping (the client's own stop path folds the same
verdict locally, this one is for a second tab / a replay).  Machine KEY,
not prose: the client's i18n catalog renders it (unknown halt strings
fall back to verbatim display)."""

_WRAP_HALT = "wrap_grace_ended"
"""The detach grace's wrap halt (the settle's client-facing KEY): the run
walks into the writer with the material gathered so far -- every run ends
with a REAL terminal state."""

_WRAP_NOTE = (
    'The connection was lost past the detach grace window -- the answer is written from the material gathered so far.'
)
"""The WRITER-facing half of the wrap halt (an honest English research
note -- the model must never see a machine key)."""

_REASON_STALLED = "stalled"
_REASON_TIME = "time_budget"
_REASON_ROUNDS = "round_budget"
_REASON_LOOP = "loop_detected"
"""The settle's ``halt_reason`` machine keys (a CLOSED set -- the
client's i18n catalog renders them): the guard-caused early ends of the
research.  ``halt`` stays the human/writer-facing prose; the reason is
what the client and the journal can branch on."""

_LOOP_WARNING = """\
<loop_warning>
This round repeated the EXACT tool calls of the previous round (identical
tools and arguments) -- re-running them will not return new evidence and
repeating once more will END the research as loop_detected.  Do ONE of two
things now: (1) change course with DIFFERENT calls in parallel -- new
keywords or another language, search_more on an existing SERP, a specific
page read via browse (if available), or evaluate on sources already in
hand; or (2) close remaining ledger items cleanly (record_findings
close_gaps with exact q text and honest close_as for unanswerable items,
update_plan marking covered subtasks done) and end your turn with NO tool
calls so the writer answers from what is gathered.
</loop_warning>"""
"""The loop guard's ONE course correction (a user message, model-facing --
NOT a ``steer`` event, which is the user's own channel)."""

_LOOP_NOTE = (
    "The research was cut short by the loop guard because the latest round repeated"
    " the previous round's tool calls verbatim.  Answer from the sources and tool"
    " results already gathered (cited by [n]) and state any still-open point"
    " plainly in one short clause without narrating the loop."
)
"""The writer-facing research note when the loop guard ends the research."""

_CONTROL_SLICE = 1.0
"""The stop-observable event wait slice (seconds): a stop is seen
within about a second mid-turn, and the per-event idle budgets keep
their exact semantics via the waited accumulator."""

_MAX_ERROR_CHARS = 600
"""Cap for the provider/transport error surfaced in the settle halt --
the client renders unknown halt strings verbatim."""


def _clean_error(raw: t.Any) -> str:
    """One-line, bounded provider/transport error text for the user face."""
    return " ".join(str(raw or "").split())[:_MAX_ERROR_CHARS]


def _ctx_snapshot(
    messages: list[dict[str, t.Any]],
    rounds: int,
    extra: t.Callable[[], dict[str, t.Any]] | None = None,
    entry_top: int = 0,
) -> dict[str, t.Any]:
    """The resume checkpoint's payload (the ``ctx`` wire event): the
    researcher's EXACT message list at the round boundary.  The copy is
    a JSON round-trip on purpose -- it freezes the list against the
    loop's later mutations AND proves the payload survives the wire;
    the client persists it out-of-log and a continued run replays it
    verbatim as the next request's conversation (the server store
    owns the checkpoint).  ``extra``
    (evaluated lazily at snapshot time) rides optional storage-only
    sections beside the messages -- the subagent registry's serialized
    handles (``snapshot_extra``).  ``entry_top`` / ``rounds`` ride as
    the resume seeds (the checkpoint envelope's ``entry_base`` /
    ``round_base``): a resume-by-reference rebuilds the dead attempt's
    id spaces from the checkpoint alone, no client arithmetic."""
    payload: dict[str, t.Any] = {
        "e": "ctx",
        "entry_base": entry_top,
        "round_base": rounds,
        "round": rounds,
        "messages": json.loads(json.dumps(messages, ensure_ascii=False, default=str)),
    }
    if extra is not None:
        try:
            sections = extra()
            if isinstance(sections, dict):
                payload.update(sections)
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("zjsearch loop: ctx snapshot extra failed: %s", exc)
    return payload


def _pending_interrupt(control: t.Any) -> tuple[str, str] | None:
    """The NON-destructive stop/preempt observation (the compaction hook
    skips itself while the user is stopping/steering -- a summary call
    must never delay either)."""
    if control is None:
        return None
    box = getattr(control, "control", control)
    peek = getattr(box, "peek_interrupt", None)
    if peek is None:
        return None
    try:
        return peek()
    except Exception:  # pylint: disable=broad-except
        return None


class _Run:
    """One run's plumbing: the transport config, the entry counter, the
    finish tally, the turn streamer."""

    def __init__(
        self,
        cfg: dict[str, t.Any],
        first_event_timeout: float,
        idle_timeout: float,
        tools: list[dict[str, t.Any]] | None = None,
        interrupt_check: t.Callable[[], tuple[str, str] | None] | None = None,
        entry_base: int = 0,
    ) -> None:
        self.cfg = cfg
        self.first_event_timeout = first_event_timeout
        self.idle_timeout = idle_timeout
        self.tools = tools
        self.interrupt_check = interrupt_check
        # the LAST mid-turn interrupt as (kind, text): "stop" or the
        # preempt's steering text -- the loop reads it when the turn
        # comes back ``interrupted``
        self.last_interrupt: tuple[str, str] = ("stop", "")
        self.tally = Tally()
        # a resumed run CONTINUES the dead attempt's entry-id space (the
        # client's timeline appends to the same run section -- entry ids
        # must never collide with the stored ones)
        self.entries = entry_base
        # the write turn's gallery counter (the {{zjs-gallery:i}} indexes)
        self.galleries = 0
        # the open entry's clock (when it opened, when it first spoke) and
        # its text channels: ``close`` carries all of it -- the per-turn
        # latency record and the DURABLE BOUNDARY (the entry's whole text)
        self._opened_at = 0.0
        self._first_at: float | None = None
        # the entry's token clock: ``tok`` is the turns' canonical usage sum
        # and ``gen_ms`` the summed GENERATION windows (first delta to turn
        # end, per turn -- tool rounds and retries excluded from neither the
        # tokens nor the window, the latter being the honest denominator of
        # tok/s).  ``close`` carries both.
        self._tok = {"in": 0, "out": 0, "cached": 0, "thoughts": 0}
        self._gen_ms = 0.0
        self._turn_first: float | None = None
        self._text: dict[str, list[str]] = {"think": [], "say": [], "answer": []}
        self._spoken: list[str] = []
        """The channels in the order they first spoke: the close lists its
        text channels the same way, so a replay builds the entry's steps in
        the order the live fold did (a say before a think stays before)."""

    def next_entry(self) -> int:
        self.entries += 1
        return self.entries

    def open_event(self, entry: int, kind: str, **fields: t.Any) -> dict[str, t.Any]:
        """The entry's ``open`` event, starting the entry's clock and its
        text channels: ``close`` carries the wall time, the time to the
        first relayed output and the entry's whole text."""
        self._opened_at = time.monotonic()
        self._first_at = None
        self._tok = {"in": 0, "out": 0, "cached": 0, "thoughts": 0}
        self._gen_ms = 0.0
        self._turn_first = None
        self._text = {"think": [], "say": [], "answer": []}
        self._spoken = []
        return {"e": "open", "id": entry, "kind": kind, **fields}

    def mark_output(self) -> None:
        """The open entry's first relayed output: its time-to-first-token
        mark, and the CURRENT turn's generation-window start."""
        if self._first_at is None:
            self._first_at = time.monotonic()
        if self._turn_first is None:
            self._turn_first = time.monotonic()

    def turn_begin(self) -> None:
        """One model turn starts: its generation window is measured fresh
        (the entry's tok/gen totals accumulate across the turns)."""
        self._turn_first = None

    def turn_end(self) -> None:
        """One model turn's stream is over: its generation window (first
        delta to here) joins the entry's sum.  The tool round runs AFTER
        this point, outside every window."""
        if self._turn_first is not None:
            self._gen_ms += (time.monotonic() - self._turn_first) * 1000
        self._turn_first = None

    def fold_turn_usage(self, meta: dict[str, t.Any]) -> None:
        """One turn's finish meta joins the entry's token sum."""
        usage = meta.get("usage")
        if isinstance(usage, dict):
            self._tok["in"] += int(usage.get("input") or 0)
            self._tok["out"] += int(usage.get("output") or 0)
            self._tok["cached"] += int(usage.get("cached") or 0)
            self._tok["thoughts"] += int(usage.get("thoughts") or 0)

    def add_text(self, channel: str, text: str) -> None:
        """One relayed text piece joins the entry's channel: ``close``
        carries the whole text, the DURABLE BOUNDARY -- think / say /
        answer deltas are live-only in the store and the journal, a
        replay reads the text off the close."""
        if not self._text[channel]:
            self._spoken.append(channel)
        self._text[channel].append(text)

    def note_output(self, channel: str, text: str) -> None:
        """A relayed delta: the first-token mark and the text piece."""
        self.mark_output()
        self.add_text(channel, text)

    def close_event(self, entry: int) -> dict[str, t.Any]:
        """The entry's ``close`` event with its timings: ``ms`` is the
        entry's whole wall time (a research entry's includes its tool
        round), ``first_ms`` -- absent when the entry never spoke -- the
        time to its first output."""
        now = time.monotonic()
        event: dict[str, t.Any] = {"e": "close", "id": entry, "ms": int((now - self._opened_at) * 1000)}
        if self._first_at is not None:
            event["first_ms"] = int((self._first_at - self._opened_at) * 1000)
        if self._tok["out"] or self._tok["in"]:
            tok = {"in": self._tok["in"], "out": self._tok["out"]}
            if self._tok["cached"]:
                tok["cached"] = self._tok["cached"]
            if self._tok["thoughts"]:
                tok["thoughts"] = self._tok["thoughts"]
            event["tok"] = tok
        gen_ms = int(self._gen_ms)
        if gen_ms > 0:
            event["gen_ms"] = gen_ms
        for channel in self._spoken:
            event[channel] = "".join(self._text[channel])
        return event

    def stream_turn(  # pylint: disable=too-many-branches, too-many-statements, too-many-locals
        self, entry: int, messages: list[dict[str, t.Any]], with_tools: bool
    ) -> t.Iterator[t.Any]:
        """One LLM turn: stream it, relay think/say deltas onto ``entry``,
        absorb the finish meta.  Yields wire events and RETURNS ``(text,
        reasoning, calls, meta, outcome)`` -- the outcome is ``"ok"``,
        ``"died"`` (transport errors and idle timeouts -- the caller
        decides fatal vs recoverable) or ``"interrupted"`` (the run's
        stop flag fired mid-turn: NOT an error, the caller ends the
        research phase on purpose)."""
        stream = LlmStream(self.cfg, messages, relay_reasoning=True, tools=self.tools if with_tools else None)
        turn_text = ""
        turn_reasoning = ""
        calls: list[dict[str, t.Any]] = []
        meta: dict[str, t.Any] = {}
        kind, payload = "end", None
        outcome = "ok"
        first = True
        self.turn_begin()
        try:
            while True:
                budget = self.first_event_timeout if first else self.idle_timeout
                waited = 0.0
                while True:
                    kind, payload = stream.wait_event(min(budget - waited, _CONTROL_SLICE))
                    if kind != "timeout":
                        break
                    waited += _CONTROL_SLICE
                    if self.interrupt_check is not None:
                        hit = self.interrupt_check()
                        if hit is not None:
                            stream.cancel()
                            self.last_interrupt = hit
                            outcome = "interrupted"
                            kind, payload = "end", None
                            break
                    if waited >= budget:
                        kind, payload = "error", "LLM stream idle timeout"
                        break
                first = False
                if outcome == "interrupted":
                    logger.warning("zjsearch loop: turn interrupted by the run's stop flag")
                    break
                if kind == "think":
                    delta = str(payload or "")
                    turn_reasoning += delta
                    self.note_output("think", delta)
                    yield {"e": "think", "id": entry, "t": delta}
                elif kind == "delta":
                    delta = str(payload or "")
                    turn_text += delta
                    self.note_output("say", delta)
                    yield {"e": "say", "id": entry, "t": delta}
                elif kind == "tool_calls":
                    calls = list(payload or [])
                else:
                    if kind == "finish":
                        meta = self.tally.absorb(payload)
                    break  # "end" / "finish" / "error" closes the turn
        finally:
            # an abandoned consumer (client disconnect) closes this
            # generator right here -- cancel the pump towards the loop
            stream.cancel()
        # the turn's generation window closes at the stream's end (the
        # tool round runs AFTER this point, outside every window); the
        # finish's usage joins the entry's token sum
        self.turn_end()
        self.fold_turn_usage(meta)
        # the turn closes on "finish" (clean) / "end" (clean, no meta) /
        # "error" (transport failure or idle timeout -- the outcome maps it)
        if kind == "error":
            logger.warning("zjsearch loop: turn stream failed: %s", payload)
            outcome = "died"
            meta["error"] = str(payload or "")
        return (turn_text, turn_reasoning, calls, meta, outcome)


def _call_sig(calls: list[dict[str, t.Any]]) -> tuple[tuple[str, str], ...] | None:
    """One round's tool-call fingerprint: sorted ``(name, normalized
    arguments)`` pairs.  Equality with the previous round's fingerprint
    means the model repeated itself verbatim -- the loop guard warns
    once, then ends the research (the stall detector cannot see this:
    an identical call makes ROUND progress while learning nothing, and
    the content-level duplicate refusals only cover search_web/reader
    keys, not browser/MCP actions).  Arguments are JSON-normalized (key
    order and whitespace are irrelevant); a call whose arguments fail
    to parse rides its raw string.  ``None`` for an empty batch."""
    if not calls:
        return None
    sig: list[tuple[str, str]] = []
    for call in calls:
        raw = str(call.get("arguments") or "")
        try:
            args = json.dumps(json.loads(raw), sort_keys=True, ensure_ascii=False)
        except (ValueError, TypeError):
            args = raw
        sig.append((str(call.get("name") or ""), args))
    return tuple(sorted(sig))


def run(  # pylint: disable=too-many-branches, too-many-locals, too-many-statements, too-many-arguments
    cfg: dict[str, t.Any],
    messages: list[dict[str, t.Any]],
    *,
    tools: list[dict[str, t.Any]] | None = None,
    executor: t.Any = None,
    max_rounds: int = 1,
    round_progress: t.Callable[[int], tuple[str, str] | None] | None = None,
    extend_budget: t.Callable[[int], tuple[int, str]] | None = None,
    continuation: t.Callable[[], str | None] | None = None,
    ask_tool: str | None = None,
    ask_shape: t.Callable[[str], dict[str, t.Any] | None] | None = None,
    direct_answer_of: t.Callable[[dict[str, t.Any]], str | None] | None = None,
    display: t.Callable[[list[dict[str, t.Any]]], list[dict[str, t.Any]]] | None = None,
    writer: t.Callable[[str | None], list[dict[str, t.Any]] | t.Any] | None = None,
    post_round_injections: t.Callable[[], list[dict[str, t.Any]]] | None = None,
    synthesizer: t.Callable[[t.Any], t.Iterator[dict[str, t.Any]] | None] | None = None,
    writer_sources: t.Callable[[], list[dict[str, t.Any]]] | None = None,
    write_intro: t.Callable[[], list[dict[str, t.Any]]] | None = None,
    gallery_validator: t.Callable[[str], list[dict[str, t.Any]]] | None = None,
    first_event_timeout: float = FIRST_EVENT_TIMEOUT,
    idle_timeout: float = IDLE_TIMEOUT,
    control: t.Any = None,
    entry_base: int = 0,
    round_base: int = 0,
    compact_state: t.Callable[[], str] | None = None,
    snapshot_extra: t.Callable[[], dict[str, t.Any]] | None = None,
    late_feed: t.Callable[[bool], tuple[list[dict[str, t.Any]], list[dict[str, t.Any]]]] | None = None,
) -> t.Iterator[dict[str, t.Any]]:
    """Drive one run, yielding wire events.  See the module docstring for
    the phase machine; the parameters:

    - ``tools`` + ``executor``: the research phase (both or neither --
      without them the run is a single WRITE turn, the AI Overview shape).
    - ``round_progress(executed_rounds)``: the stall detector -- ``None``
      keeps researching, a ``(note, halt_reason)`` pair explains the halt
      and ends the phase (the note rides the writer prompt, the reason
      the settle event).
    - ``ask_tool`` + ``ask_shape(arguments) -> {intro, questions} | None``:
      the human-in-the-loop escape hatch; an unusable ask degrades to an
      error settle.
    - ``direct_answer_of(call) -> str | None``: the DIRECT answer control
      -- a USABLE, SOLO call ends the research at once and the write
      phase streams the submitted answer itself (no writer call).
      Anything else (no answer, a mixed batch) is left to the executor.
    - ``display(calls) -> rows``: the timeline rows of one turn's calls.
    - ``writer(halt) -> messages`` (an awaitable return is bridged onto
      the shared loop), ``writer_sources() -> entries``: the WRITE phase.
    - ``write_intro() -> events``: the single write's intro events
      (the boundary-claimed document's outline announce), yielded after
      the sources event at the exact position the per-section
      synthesizer's first snapshot used to occupy.
    - ``synthesizer(tally) -> iterator | None``: the write boundary's
      SHAPE RESOLVER -- consumes the flip/pick signals, stashes the
      write structure for the single writer, and normally returns
      ``None`` (defer to the writer above; the document is ONE write
      turn).  A non-None return still means the callable owns the whole
      write phase (streams to the settle itself); a raised exception
      settles as an error, never a silent fallback mid-document.
    - ``gallery_validator(body) -> items``: the ``zjs-images`` fence
      whitelist (invented urls are dropped server-side).
    - ``control``: the RUN HOST handle (duck-typed: ``directives()``,
      ``interrupt()``, ``poll_steer()``, ``drain_steers()``) -- boundary
      directives (``stop`` ends the research without the writer; ``wrap``
      halts INTO the writer with the material gathered; ``steer``
      injects the user's message) and the mid-turn interrupt check (the
      event wait is sliced so a stop/preempt cancels the in-flight
      stream within ~1s; a preempt carries its steering text and the run
      CONTINUES on the steered course).
    - ``entry_base`` / ``round_base``: a CONTINUED run's seeds -- the
      dead attempt's entry-id and round counts, so the resumed stream's
      timeline ids never collide with the stored ones and the stall
      detector's accounting carries over.
    - ``compact_state``: renders the AUTHORITATIVE state block (findings
      ledger / task card / source table) that rides every compaction
      summary injection -- the summary model's prose is support, never
      the record.
    - ``snapshot_extra``: optional STORAGE-ONLY sections beside the ctx
      checkpoint's messages (the serialized subagent registry).
    - ``late_feed(final)``: the BACKGROUND lane's drain -- ``(wire events,
      user messages to inject)`` gathered by detached work (the
      subagents that went background) since the last boundary; called at
      every round boundary and once with ``final=True`` before the write
      phase opens.
    """
    run_state = _Run(
        cfg,
        first_event_timeout,
        idle_timeout,
        tools,
        interrupt_check=control.interrupt if control else None,
        entry_base=entry_base,
    )
    researching = bool(tools and executor is not None)
    rounds = round_base
    halt_message: str | None = None
    halt_reason: str | None = None
    carried_error: str | None = None
    refusals = 0
    stop_requested = False
    length_continues = 0
    last_call_sig: tuple[tuple[str, str], ...] | None = None
    loop_warned = False
    direct_answer: str | None = None
    compactor = compact.Compactor(cfg, compact_state=compact_state, tally=run_state.tally) if researching else None

    def poll_control() -> tuple[str, dict] | None:
        """Fold the host's boundary directives into the loop's state;
        RETURNS the one drained steer as ``(text, extra_fields)`` -- the
        caller injects the text and yields the steer event with the
        fields spread on top (the control endpoints' structured meta) --
        or ``None``."""
        nonlocal stop_requested, halt_message, carried_error
        if control is None:
            return None
        try:
            directives = control.directives()
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("zjsearch loop: control poll failed: %r", exc)
            return None
        steered: tuple[str, dict] | None = None
        for directive in directives:
            action = str(directive.get("action") or "")
            if action == "stop":
                stop_requested = True
            elif action == "wrap":
                # the wrap halt rides BOTH surfaces, in each one's own
                # language: the writer's prompt gets the honest English
                # note, the settle's halt carries the client-facing KEY
                # (the i18n catalog renders it)
                halt_message = halt_message or _WRAP_NOTE
                carried_error = carried_error or _WRAP_HALT
            elif action == "steer":
                text = str(directive.get("text") or "")
                if text:
                    extra = {k: v for k, v in directive.items() if k not in ("action", "text")}
                    steered = (text, extra)
        return steered

    def inject_steering(text: str) -> None:
        """One steered course correction as the newest user message."""
        from searx.zjsearch.ai.prompts import spine  # pylint: disable=import-outside-toplevel

        messages.append({"role": "user", "content": spine.block("user_steering", text)})

    if not researching:
        # the DIRECT run's phase (the zero-tool case -- greeting, chat, a
        # writing task): ONE ideate segment, the non-search path's own
        # identity (Vane's "Brainstorming..." borrow) -- without it the
        # run would show no strip at all and read as a broken search
        current_phase = "ideate"
        yield {"e": "phase", "name": current_phase}
    if researching:
        # the coarse phase spine (the closed set's one coarse event): the
        # run opens in "plan" -- the first turn reads the material and
        # lays out the approach -- and flips to "research" the moment a
        # round's calls actually execute (micro-activity belongs to the
        # entries; this spine only tells the user where they are)
        current_phase = "plan"
        yield {"e": "phase", "name": current_phase}
        # the FIRST resume checkpoint: the seeded conversation is the only
        # copy of itself -- a process death before the first round
        # completes must still be continuable
        yield _ctx_snapshot(messages, rounds, extra=snapshot_extra, entry_top=run_state.entries)
        extended = False
        while halt_message is None:
            if rounds >= max_rounds:
                # THE BUDGET TAIL: one judged extension per run -- the
                # gate reads the ledger for what the research actually
                # found (an open ledger with live material earns more
                # rounds, a closed one wraps to the writer), model-facing
                # through the next turn's user message.
                if extend_budget is None or extended:
                    halt_reason = halt_reason or _REASON_ROUNDS
                    break
                extended = True
                try:
                    extra, reason = extend_budget(rounds)
                except Exception as exc:  # pylint: disable=broad-except
                    logger.warning(
                        "zjsearch loop: budget extension gate failed: %s: %s",
                        type(exc).__name__,
                        str(exc)[:200],
                    )
                    halt_reason = halt_reason or _REASON_ROUNDS
                    break
                if extra <= 0:
                    halt_reason = halt_reason or _REASON_ROUNDS
                    break
                max_rounds = rounds + extra
                messages.append(
                    {
                        "role": "user",
                        "content": f"<budget_extension>{reason or 'the research is genuinely mid-flight'} -- {extra} more research rounds were granted; close the remaining gaps and wrap up within them.</budget_extension>",
                    }
                )
            if late_feed is not None:
                # the BACKGROUND lane's flush: detached work's timeline
                # events, then its settled results as user messages the
                # model reads before the next turn composes
                try:
                    lane_events, lane_messages = late_feed(False)
                except Exception as exc:  # pylint: disable=broad-except
                    logger.warning("zjsearch loop: late feed failed: %r", exc)
                    lane_events, lane_messages = [], []
                for lane_event in lane_events:
                    yield lane_event
                if lane_messages:
                    messages.extend(lane_messages)
            if compactor is not None and _pending_interrupt(control) is None:
                # the round boundary is the compaction hook: micro first
                # (free), then the auto summary at/above the threshold --
                # never while a stop/preempt is pending
                yield from compactor.maybe_compact(messages, next_round=rounds + 1)
            entry = run_state.next_entry()
            yield run_state.open_event(entry, _RESEARCH, round=rounds + 1)
            turn_text, turn_reasoning, calls, meta, outcome = yield from run_state.stream_turn(entry, messages, True)
            if compactor is not None:
                compactor.observe(meta)
            if outcome == "interrupted":
                # the interrupt fired mid-turn: a deliberate end, never an
                # error -- a STOP closes the research without the writer;
                # a PREEMPT injects its steering text and the loop
                # CONTINUES on the steered course
                ikind, itext = run_state.last_interrupt or ("stop", "")
                yield run_state.close_event(entry)
                if ikind == "preempt" and itext:
                    yield {"e": "steer", "text": itext, "delivery": "preempt", "status": "drained"}
                    inject_steering(itext)
                    continue
                stop_requested = True
                break
            if outcome == "died":
                # a provider CONTEXT-OVERFLOW rejection gets one forced
                # compaction and a turn retry (the reactive tier) before
                # the run gives up
                if (
                    compactor is not None
                    and compactor.overflow_used < compactor.overflow_retries
                    and compact.looks_like_overflow(str((meta or {}).get("error") or ""))
                ):
                    compactor.overflow_used += 1
                    compacted = False
                    for compact_event in compactor.maybe_compact(messages, next_round=rounds + 1, force=True):
                        compacted = True
                        yield compact_event
                    if compacted:
                        logger.warning("zjsearch loop: context overflow -- compacted, retrying the turn")
                        yield run_state.close_event(entry)
                        continue
                # a research turn died mid-stream: the transport blip must
                # not throw away the whole run -- the writer still answers
                # from the sources gathered so far; keep the provider's
                # real error for the settle halt when there is one
                provider_error = _clean_error((meta or {}).get("error"))
                carried_error = carried_error or (provider_error or "the AI stream was cut before any content")
                yield run_state.close_event(entry)
                break
            ask_call = next((c for c in calls if str(c.get("name")) == ask_tool), None) if ask_tool else None
            if ask_call is not None:
                # the human-in-the-loop escape hatch: the turn's calls event
                # flies first (the timeline records the ask like any round),
                # then the ask payload ends the run as ``awaiting`` -- the
                # answers travel back as clarifications on the next request
                yield {"e": "calls", "id": entry, "round": rounds + 1, "items": (display or _noop_display)(calls)}
                shaped = (ask_shape or (lambda _: None))(str(ask_call.get("arguments") or "{}"))
                yield run_state.close_event(entry)
                if shaped:
                    yield {"e": "ask", **shaped}
                    yield wire.settle("awaiting", halt="awaiting the user's direction")
                else:
                    yield wire.settle("error", halt="the model asked an unusable question")
                return
            submitted = direct_answer_of(calls[0]) if direct_answer_of is not None and len(calls) == 1 else None
            if submitted is not None:
                # the model answered in its research turn: the row settles
                # like any call (the answer's length is its metric), then
                # the run takes the WRITE BOUNDARY with the submitted text
                # -- the ordinary steer discards and settle, minus the
                # writer call
                yield {"e": "calls", "id": entry, "round": rounds + 1, "items": (display or _noop_display)(calls)}
                yield {"e": "call", "id": entry, "call": 1, "status": "ok", "chars": len(submitted)}
                yield run_state.close_event(entry)
                direct_answer = submitted
                break
            if not calls:
                steered = poll_control()
                if stop_requested:
                    yield run_state.close_event(entry)
                    break
                if steered:
                    # a steer outranks the ledger-closure contract: the
                    # steered course correction takes the next user slot
                    # and the run keeps researching on it
                    steer_text, steer_extra = steered
                    yield {
                        "e": "steer",
                        "text": steer_text,
                        "delivery": "guide",
                        "status": "drained",
                        **steer_extra,
                    }
                    inject_steering(steer_text)
                    continue
                if str((meta or {}).get("finish") or "") == "length" and turn_text and length_continues < 3:
                    # the reply was truncated by the OUTPUT cap: keep the
                    # partial text and ask for a direct continuation --
                    # saner than letting the ledger-closure contract read
                    # a cut-off turn as "stopped researching" (capped at
                    # three so a runaway output loop still ends)
                    length_continues += 1
                    yield run_state.close_event(entry)
                    messages.append({"role": "assistant", "content": turn_text})
                    messages.append({"role": "user", "content": compact.LENGTH_RESUME_NOTE})
                    continue
                # the model stopped researching: the phase is over --
                # UNLESS the ledger-closure contract says otherwise (the
                # run ends when the LEDGER closes, not when the model got
                # bored): the continuation note goes back as a user
                # message and the loop runs another turn
                yield run_state.close_event(entry)
                note = None
                if continuation is not None:
                    try:
                        note = continuation()
                    except Exception as exc:  # pylint: disable=broad-except
                        logger.warning("zjsearch loop: continuation check failed: %r", exc)
                        note = None
                if note and refusals < 2:
                    refusals += 1
                    messages.append({"role": "user", "content": note})
                    continue
                if note:
                    # the nudges are spent but the ledger is still open --
                    # the WRITER must know the plan was not completed (an
                    # honest research_note beats a confident partial)
                    halt_message = note
                    halt_reason = halt_reason or _REASON_STALLED
                break
            rounds += 1
            yield {"e": "calls", "id": entry, "round": rounds, "items": (display or _noop_display)(calls)}
            if current_phase == "plan":
                current_phase = "research"
                yield {"e": "phase", "name": current_phase}
            filled: list[tuple[dict[str, t.Any], str] | None] = [None] * len(calls)
            try:
                for event in executor(calls):
                    if event[0] == TOOL_RESULTS:
                        _align_results(event[1], filled)
                    else:
                        yield _stamp(event, entry)
            except Exception as exc:  # pylint: disable=broad-except
                logger.warning("zjsearch loop: tool executor failed: %s: %s", type(exc).__name__, str(exc)[:300])
            messages.append(
                echo.assistant_tool_calls_message(
                    turn_text,
                    calls,
                    echo.echo_blocks((meta.get("usage") or {}).get("thinking_blocks") or [], turn_reasoning),
                    encrypted_content=str(meta.get("encrypted_content") or ""),
                    reasoning_items=meta.get("reasoning_items") or [],
                )
            )
            for index, call in enumerate(calls):
                pair = filled[index]
                messages.append(
                    echo.tool_result_message(call, pair[1] if pair else f"error: the {call.get('name')} tool failed")
                )
            if post_round_injections is not None:
                # e.g. inspect_image's fetched pictures ride the next turn as a
                # USER message -- user turns accept image parts on every dialect
                for message in post_round_injections():
                    messages.append(message)
            # the round-boundary resume checkpoint: the conversation is
            # COMPLETE through this round's tool results -- exactly the
            # state a continued run replays
            yield _ctx_snapshot(messages, rounds, extra=snapshot_extra, entry_top=run_state.entries)
            yield run_state.close_event(entry)
            if round_progress is not None:
                # the progress verdict lands AFTER the round's results are in
                # the conversation: the next loop iteration sees the halt.
                # A None verdict is the healthy keep-researching answer, not
                # a failure -- only a raised exception warns.
                try:
                    verdict = round_progress(rounds)
                except Exception as exc:  # pylint: disable=broad-except
                    logger.warning("zjsearch loop: round progress check failed: %r", exc)
                    verdict = None
                if verdict is not None:
                    halt_message = verdict[0]
                    halt_reason = halt_reason or verdict[1]
            if halt_message is None:
                # THE TOOL-CALL LOOP GUARD (the stall detector's blind
                # spot): a round whose calls are byte-identical to the
                # previous round's learns nothing new -- the first
                # repetition earns ONE course correction, the second ends
                # the research (the writer answers from what was
                # gathered).  Consulted only on rounds that executed.
                sig = _call_sig(calls)
                if sig is not None:
                    if sig == last_call_sig:
                        if loop_warned:
                            halt_message = _LOOP_NOTE
                            halt_reason = halt_reason or _REASON_LOOP
                        else:
                            loop_warned = True
                            messages.append({"role": "user", "content": _LOOP_WARNING})
                    else:
                        loop_warned = False
                    last_call_sig = sig
            steered = poll_control()
            if stop_requested:
                break
            if steered:
                steer_text, steer_extra = steered
                yield {
                    "e": "steer",
                    "text": steer_text,
                    "delivery": "guide",
                    "status": "drained",
                    **steer_extra,
                }
                inject_steering(steer_text)

        if stop_requested:
            # a stop SKIPS the write phase on purpose: stopping means
            # stopping -- the settle is an honest error whose halt names
            # the cause (the aborting client folds its own stopped state;
            # this settle is what a second tab / a replay sees)
            yield wire.settle("error", halt=_STOP_HALT, **run_state.tally.settle_kwargs())
            return
        if control is not None:
            # the guide lane CLOSES at the write phase: the leftovers die
            # VISIBLY (the client's pending chips flip to "not delivered"),
            # never silently
            try:
                leftovers = control.drain_steers()
            except Exception as exc:  # pylint: disable=broad-except
                logger.warning("zjsearch loop: steer drain failed: %r", exc)
                leftovers = []
            for text, steer_extra in leftovers:
                yield {
                    "e": "steer",
                    "text": text,
                    "delivery": "guide",
                    "status": "discarded",
                    **steer_extra,
                }
        if late_feed is not None:
            # the write phase's bounded lane wait (final=True): detached
            # background work gets its last chance to settle and flush --
            # the digests are already in the writer's feed via promotion,
            # this drains the remaining timeline events into the wire
            try:
                lane_events, lane_messages = late_feed(True)
            except Exception as exc:  # pylint: disable=broad-except
                logger.warning("zjsearch loop: final late feed failed: %r", exc)
                lane_events, lane_messages = [], []
            for lane_event in lane_events:
                yield lane_event
            if lane_messages:
                messages.extend(lane_messages)

        if direct_answer is not None:
            yield from _direct_turn(run_state, direct_answer)
            return
        if synthesizer is not None or writer is not None:
            # the researcher/writer handoff: the recalled past-research
            # sources fly as one sources event (numbered AFTER the live
            # feed's final [n], so the answer can cite them), then a FRESH
            # completion writes the reader-facing answer
            current_phase = "write"
            yield {"e": "phase", "name": current_phase}
            if writer_sources is not None:
                try:
                    entries = writer_sources()
                except Exception as exc:  # pylint: disable=broad-except
                    logger.warning("zjsearch loop: writer sources failed: %r", exc)
                    entries = []
                if entries:
                    yield {"e": "sources", "items": entries}
            if synthesizer is not None:
                # the write boundary's SHAPE RESOLVER: consumes the
                # flip/pick signals and stashes the single write's
                # structure (the resolution is the call's first act, so a
                # defer can never follow a streamed section).  A non-None
                # return still owns the write phase to the settle; a
                # RAISED exception settles as an error.
                try:
                    sections = synthesizer(run_state.tally)
                except Exception as exc:  # pylint: disable=broad-except
                    logger.warning("zjsearch loop: synthesizer failed: %r", exc)
                    yield wire.settle(
                        "error", halt=f"the report synthesis failed: {exc}", **run_state.tally.settle_kwargs()
                    )
                    return
                if sections is not None:
                    yield from sections
                    return
            if write_intro is not None:
                # the boundary-claimed document's announce (the outline
                # event): the single write's intro -- the position the
                # per-section synthesizer's first snapshot used to occupy
                try:
                    intro_events = write_intro()
                except Exception as exc:  # pylint: disable=broad-except
                    logger.warning("zjsearch loop: write intro failed: %r", exc)
                    intro_events = []
                yield from intro_events
            try:
                built = writer(halt_message)
            except Exception as exc:  # pylint: disable=broad-except
                logger.warning("zjsearch loop: writer messages failed: %r", exc)
                built = None
            if built is not None and inspect.isawaitable(built):
                # an async writer builds the embedding-ranked context (the
                # relevance order): the loop executes on the WSGI thread, the
                # coroutine bridges onto the shared network loop where the
                # embedding SDK rides.  BOUNDED: the bridge was the one
                # unbounded .result() in the harness (the relevance order's
                # legs are individually budgeted -- rerank 20s / embed 8s --
                # so the bridge only needs their sum as a backstop); on
                # timeout the chronological eviction stands, silently --
                # real build errors still propagate (the settle reports
                # them, a silent degradation would only mask a bug)
                try:
                    built = asyncio.run_coroutine_threadsafe(built, get_loop()).result(45.0)
                except concurrent.futures.TimeoutError:
                    logger.warning("zjsearch loop: writer build bridge timed out (45s) -- chronological order stands")
                    built = None
            if built:
                messages = built

    yield from _write_turn(run_state, messages, carried_error, gallery_validator, halt_reason)


def _write_turn(  # pylint: disable=too-many-branches, too-many-statements, too-many-locals
    run_state: _Run,
    messages: list[dict[str, t.Any]],
    carried_error: str | None,
    gallery_validator: t.Callable[[str], list[dict[str, t.Any]]] | None,
    halt_reason: str | None = None,
) -> t.Iterator[dict[str, t.Any]]:
    """One WRITE turn: a fresh completion whose ``answer`` deltas are the
    run's answer (narration never mixes in).  The ``related`` /
    ``zjs-images`` fences are intercepted server-side.  A stream that
    closes with zero relayed events retries ONCE; a reasoning-only writer
    is NOT retried (the identical request would repeat the misroute)."""
    run_state.tally.phase = "write"
    entry = run_state.next_entry()
    yield run_state.open_event(entry, _WRITE)
    splitter = fences.FenceSplitter()
    answered = False
    reasoning = False
    transport_error = ""
    for attempt in (1, 2):
        outcome, failure = yield from _write_attempt(run_state, messages, entry, splitter, gallery_validator)
        if outcome == "content":
            answered = True
            break
        if outcome == "failed":
            # the transport errored -- the identical request would repeat
            # it; keep the provider's real error for the settle halt
            transport_error = failure
            break
        if outcome == "reasoning":
            # the model misrouted everything into its reasoning channel --
            # the identical request would repeat it
            reasoning = True
            break
        # an "empty" attempt (no events at all) retries ONCE; the halt
        # reason must still name it honestly -- a twice-empty stream is NOT
        # a reasoning misroute (found by the audit round, 2026-11)
        logger.warning("zjsearch loop: the writer produced no events (attempt %d/2)", attempt)
    prose, closed = splitter.finish()
    if prose:
        run_state.add_text("answer", prose)
        yield {"e": "answer", "t": prose}
    for fence_kind, body in closed:
        yield from _fence(fence_kind, body, gallery_validator, run_state)
    yield run_state.close_event(entry)
    if not answered:
        halt = (
            transport_error
            or carried_error
            or (
                "the model answered in its reasoning channel only -- no answer text"
                if reasoning
                else "the model returned no answer text"
            )
        )
        yield wire.settle("error", halt=halt, **run_state.tally.settle_kwargs())
        return
    yield wire.settle("done", halt=carried_error or None, halt_reason=halt_reason, **run_state.tally.settle_kwargs())


def _direct_turn(run_state: _Run, answer: str) -> t.Iterator[dict[str, t.Any]]:
    """The write entry of a DIRECT answer: the researcher submitted the
    answer itself (the ``direct_answer`` control tool), so the write
    phase is one entry streaming that text -- no writer call.  The text
    rides the same fence splitter as a write turn (a stray fence is
    handled, never shown raw) and the settle is the ordinary done."""
    run_state.tally.phase = "write"
    entry = run_state.next_entry()
    yield {"e": "phase", "name": "write"}
    yield run_state.open_event(entry, _WRITE)
    splitter = fences.FenceSplitter()
    run_state.mark_output()
    for piece in (answer, None):
        prose, closed = splitter.feed(piece) if piece is not None else splitter.finish()
        if prose:
            run_state.add_text("answer", prose)
            yield {"e": "answer", "t": prose}
        for fence_kind, body in closed:
            yield from _fence(fence_kind, body, None, run_state)
    yield run_state.close_event(entry)
    yield wire.settle("done", **run_state.tally.settle_kwargs())


def _write_attempt(  # pylint: disable=too-many-branches
    run_state: _Run,
    messages: list[dict[str, t.Any]],
    entry: int,
    splitter: fences.FenceSplitter,
    gallery_validator: t.Callable[[str], list[dict[str, t.Any]]] | None,
) -> t.Generator[t.Any, None, tuple[str, str]]:
    """One writer stream attempt: relay think/answer deltas through the
    fence splitter.  Yields wire events and RETURNS ``(outcome, error)``
    -- outcome is ``"content"`` (the answer channel spoke),
    ``"reasoning"`` (only the reasoning channel did), ``"failed"`` (the
    transport errored, error carries the provider text) or ``"empty"``."""
    stream = LlmStream(run_state.cfg, messages, relay_reasoning=True)
    first = True
    spoke_answer = False
    spoke_think = False
    run_state.turn_begin()
    try:
        while True:
            wait = _event_wait(first, run_state.first_event_timeout, run_state.idle_timeout)
            kind, payload = stream.next_event(wait)
            first = False
            if kind == "delta":
                run_state.mark_output()
                prose, closed = splitter.feed(str(payload or ""))
                if prose:
                    spoke_answer = True
                    run_state.add_text("answer", prose)
                    yield {"e": "answer", "t": prose}
                for fence_kind, body in closed:
                    yield from _fence(fence_kind, body, gallery_validator, run_state)
            elif kind == "think":
                delta = str(payload or "")
                run_state.note_output("think", delta)
                spoke_think = True
                yield {"e": "think", "id": entry, "t": delta}
            elif kind == "finish":
                run_state.tally.absorb(payload)
                # the write entry's close must carry its OWN tok beside
                # gen_ms (the research turns fold in stream_turn; without
                # this the footer's generation speed has a window with no
                # writer tokens)
                run_state.fold_turn_usage(payload)
            elif kind == "error":
                logger.warning("zjsearch loop: writer stream failed: %s", payload)
                return "failed", _clean_error(payload)
            else:
                break  # "end" closes the writer
    finally:
        stream.cancel()
        run_state.turn_end()
    # the honest outcome: a stream that closed WITHOUT an answer delta is
    # not content -- the caller's retry/abort contract depends on telling
    # a reasoning-only misroute apart from a fully empty stream
    if spoke_answer:
        return "content", ""
    return ("reasoning" if spoke_think else "empty"), ""


def _fence(
    kind: str,
    body: str,
    gallery_validator: t.Callable[[str], list[dict[str, t.Any]]] | None,
    run_state: _Run,
) -> t.Iterator[dict[str, t.Any]]:
    """One closed fence: ``related`` queues the questions (a pre-settle
    related event), a ``zjs-images`` group is validated server-side and
    emitted as a gallery event plus its placeholder delta at the fence's
    position in the answer."""
    if kind == "related":
        found = fences.parse_related_questions(body)
        if found:
            yield {"e": "related", "items": found[:3]}
        writer_title = fences.parse_related_title(body)
        if writer_title:
            yield {"e": "title", "text": writer_title}
        return
    if gallery_validator is None:
        return
    items = gallery_validator(body)[:4]
    if not items:
        return
    index = run_state.galleries
    run_state.galleries += 1
    mark = f"\n{{{{zjs-gallery:{index}}}}}\n"
    # the placeholder RIDES the answer text: the client's renderer expands
    # `{{zjs-gallery:i}}` positions against the galleries array -- a gallery
    # event alone would leave the group stored but never rendered
    run_state.add_text("answer", mark.strip())
    yield {"e": "answer", "t": mark.strip()}
    yield {"e": "gallery", "items": items}


def _align_results(
    pairs: list[tuple[dict[str, t.Any], str]],
    filled: list[tuple[dict[str, t.Any], str] | None],
) -> None:
    """Fold the executor's terminal tool_results into the per-call slots
    (aligned BY POSITION with the round's calls)."""
    for index, pair in enumerate(pairs):
        filled[index] = pair


def _stamp(event: tuple[str, t.Any], entry: int) -> dict[str, t.Any]:
    """An executor event as a wire event, stamped with the current entry
    (the tasks event keeps its round + in-round call id INSIDE the
    payload -- the client addresses the step by entry and the row by
    call)."""
    kind, payload = event
    stamped = {"entry": entry, **(payload or {})}
    if kind == "call":
        return {"e": "call", "id": entry, **stamped}
    return {"e": kind, **stamped}


def _noop_display(calls: list[dict[str, t.Any]]) -> list[dict[str, t.Any]]:
    return [{"id": index, "tool": str(call.get("name") or ""), "q": ""} for index, call in enumerate(calls, 1)]


def _event_wait(first: bool, first_event_timeout: float, idle_timeout: float) -> float:
    """Seconds to wait for the next stream event."""
    return first_event_timeout if first else idle_timeout
