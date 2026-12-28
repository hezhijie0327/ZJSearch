# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run host: the live-run registry that decouples a research run's
life from its client connection.

Today a run dies with its HTTP response -- the client's generator close
cancels the LLM pump mid-turn and everything after is lost, which is
why "recovery" could only ever mean starting a new run.  The host
inverts the ownership: the run executes on a DRIVER THREAD (the route
spawns it), every wire event is published into a per-run buffer under a
monotonic ``seq``, and HTTP responses degrade into SUBSCRIBERS --
backlog replay + a live queue.  A disconnect is a DETACH: the driver
keeps going, and the run can be reattached with
``after_seq=N`` (the same run, the same [n] registry -- not a restart).

Detach policy (2026-10-14): EVERY research run LINGERS -- a run with
zero subscribers is never auto-wrapped; a closed tab means "collect
later", and the run researches until the ledger closes (the stall and
runaway guards still bound it) or the user's explicit stop/wrap-up lands.
Only a ``linger=False`` caller (none today) gets the old grace-window
auto-wrap back.  A terminal handle is retained for a short TTL so a
late attacher can still fetch the true ending; then the sweep drops it
(the durable copies are the run journal and the store projection).

The ``ControlBox`` is the run's inbound control plane: the stop flag,
the steer lane (FIFO, one drain per round boundary) and the preempt
slot (an immediate mid-turn interrupt carrying its own steering text).
The loop observes the box through narrow callables -- boundary directive
polling, a mid-turn interrupt check (the event wait is sliced so an
interrupt is seen within ~1s without weakening the idle-timeout
contract) and the guide lane's drain.  Pure stdlib threading: no flask,
no event loop -- unit tests run it bare.

The subscriber lane is BOUNDED and COALESCED: a subscriber that stops
draining is dropped past ``SUBSCRIBER_MAX_LINES`` queued lines or
``SUBSCRIBER_MAX_BYTES`` queued payload (its reader ends the stream and
the client's reattach ladder re-subscribes from its last seen seq --
the buffer still holds every line); each drain leaves as ONE chunk
instead of one write per line (a write turn streams ~250 deltas a
second, and an NDJSON reader never sees chunk boundaries); and
``finish()`` puts a sentinel into every live queue, so a parked reader
wakes at once instead of noticing the finished flag on its next poll
slice.
"""

import json
import logging
import queue
import secrets
import threading
import time
import typing as t
from collections import deque

from searx.zjsearch.ai.agent import wire

logger = logging.getLogger(__name__)

GRACE_DEFAULT = 90.0
"""Retired with the auto-wrap: every research run registers ``linger``,
so the grace never fires (the knob remains for a non-linger caller)."""

TERMINAL_TTL = 3600.0
"""How long a finished handle stays fetchable for a late attach (the
resume upgrade: the true ending instead of a findings-handoff
restart)."""

POLL_SLICE = 1.0
"""The subscription wait slice: subscriber cancellation and the driver
finished-flag are observed within about a second."""

HEARTBEAT_S = 15.0
"""Quiet time before one subscription emits a heartbeat line: a long
model turn or tool round keeps the socket silent far longer than a
human's patience -- the frame proves the transport and the process are
alive, lets the client's watchdog count the line as liveness, and
carries ``touch()`` (an attached reader keeps the detach grace alive
exactly like the POST keepalive)."""

SUBSCRIBER_MAX_LINES = 4096
"""One subscriber's queued-line cap (``SUBSCRIBER_MAX_BYTES`` is the
other half): a reader that stopped draining -- a stalled socket, a
frozen tab -- is dropped instead of buffering a run's whole tail.  The
event-feed doctrine (a bounded queue that fails its slow subscriber):
the client already owns the recovery, and the host buffer holds every
line for the reattach."""

SUBSCRIBER_MAX_BYTES = 8 * 1024 * 1024
"""The byte twin of the line cap: live browser frames are base64 JPEG
lines of ~100 KB, so a line count alone would pin megabytes on a
stalled reader."""

EPHEMERAL: t.Final = frozenset(("think", "say", "answer"))
"""The LIVE-ONLY wire events: text deltas never reach the journal -- the
entry's ``close`` carries the whole text (the durable boundary), so a
run's journal is its structure, not its tokens."""

_DONE = None
"""The finish sentinel ``finish()`` puts into every live subscriber
queue: a parked getter wakes at once.  Wire lines are always ``str``,
so ``None`` can never collide with one."""


def _replay_line(event: dict[str, t.Any], line: str) -> str:
    """The buffer's copy of one wire line: a ``browser`` mirror event
    loses its volatile ``img`` bytes (the record stays -- url, title,
    action -- only the JPEG does not ride a replay)."""
    if event.get("e") != "browser" or "img" not in event:
        return line
    try:
        payload = json.loads(line)
    except ValueError:
        return line
    payload.pop("img", None)
    return json.dumps(payload, ensure_ascii=False) + "\n"


MAX_PENDING_STEERS = 3
"""The steer lane's queue cap: a chatty user cannot pile unbounded
instructions onto one boundary; an overflow answers the CONTROL
endpoint 422 and the client's chip never pends."""


class ControlBox:
    """The run's inbound controls: the stop flag, the steer lane (FIFO,
    ONE drain per round boundary) and the preempt slot (an immediate
    mid-turn interrupt carrying its own steering text)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop = False
        self._wrap = False
        self._preempt: str | None = None
        self._steers: "deque[tuple[str, dict | None]]" = deque()
        self._pending_template: dict | None = None
        self._pending_shape: str | None = None

    def stop(self) -> None:
        with self._lock:
            self._stop = True

    def stopped(self) -> bool:
        with self._lock:
            return self._stop

    def wrap(self) -> None:
        """Non-destructive wrap flag on the shared ControlBox so in-flight
        subagent pumps (which hold ``state.run_control``, this ControlBox)
        can observe a wrap without calling the steer-draining directives()."""
        with self._lock:
            self._wrap = True

    def wrapping(self) -> bool:
        with self._lock:
            return self._wrap

    def snapshot(self) -> dict[str, t.Any]:
        """Read-only view of the pending control plane (the reload
        rehydration): queued steer texts in delivery order, the pending
        template/shape picks and the stop flag."""
        with self._lock:
            return {
                "stopped": self._stop,
                "steers": [text for text, _meta in self._steers],
                "template": self._pending_template,
                "shape": self._pending_shape,
            }

    def steer(self, text: str, preempt: bool = False, meta: dict | None = None) -> bool:
        """Queue one steering message; ``False`` when the guide lane's
        queue is full (the endpoint answers 422).  ``meta`` rides the
        drained steer EVENT as top-level fields -- the structured lane the
        control endpoints use to say WHY they steered (the direct-answer
        pick's ``{"shape": "direct"}`` is what lets the client fold the
        run's output-shape state back, replay-stable)."""
        with self._lock:
            if preempt:
                self._preempt = text
                return True
            if len(self._steers) >= MAX_PENDING_STEERS:
                return False
            self._steers.append((text, meta))
            return True

    def interrupt(self) -> tuple[str, str] | None:
        """The mid-turn observation, in priority order: ``("stop", "")``,
        ``("preempt", text)`` or ``None``.  The preempt slot is CONSUMED
        here (a one-shot interrupt)."""
        with self._lock:
            if self._stop:
                return ("stop", "")
            if self._preempt is not None:
                text = self._preempt
                self._preempt = None
                return ("preempt", text)
        return None

    def peek_interrupt(self) -> tuple[str, str] | None:
        """The NON-destructive observation (same priority order): the
        subagent pump polls this to propagate a stop/preempt into the
        running children WITHOUT consuming the lead's own preempt slot --
        the lead's loop must still see it and inject the steering."""
        with self._lock:
            if self._stop:
                return ("stop", "")
            if self._preempt is not None:
                return ("preempt", self._preempt)
        return None

    def poll_steer(self) -> tuple[str, dict | None]:
        """The boundary's ONE guide-lane drain (FIFO): the text plus the
        endpoint's meta (``None`` on a plain user steer)."""
        with self._lock:
            if self._steers:
                return self._steers.popleft()
        return ("", None)

    def retract(self, text: str) -> bool:
        """Withdraw ONE matching pending steering message (the composer's
        chip dismiss). Removes one guide-lane entry and/or clears the
        preempt slot if it still holds this text. Returns whether anything
        was still queued -- an already-drained message answers False (it
        has already been handed to the model and is no longer pending)."""
        with self._lock:
            removed = False
            for pair in self._steers:
                if pair[0] == text:
                    self._steers.remove(pair)
                    removed = True
                    break
            if self._preempt == text:
                self._preempt = None
                removed = True
            return removed

    def reorder(self, texts: list[str]) -> bool:
        """Permute the guide lane to match ``texts`` (the client's drag
        order -- the head lands at the next boundary first).  ``False``
        on any disagreement with the live queue (a stale client view:
        a steer drained or a chip retracted mid-drag) -- the caller keeps
        its own order rather than guessing."""
        with self._lock:
            current = [text for text, _meta in self._steers]
            if sorted(texts) != sorted(current):
                return False
            pool: "dict[str, list[tuple[str, dict | None]]]" = {}
            for pair in self._steers:
                pool.setdefault(pair[0], []).append(pair)
            self._steers.clear()
            self._steers.extend(pool[text].pop(0) for text in texts)
            return True

    def drain_steers(self) -> list[tuple[str, dict | None]]:
        """Everything the guide lane never delivered (the write phase
        closed the lane -- the leftovers surface as visible discards)."""
        with self._lock:
            out = list(self._steers)
            self._steers.clear()
            return out

    def set_template(self, template: dict) -> None:
        """The rail's output-structure control: one PENDING template for
        the write boundary -- the shape resolver hands its sections to
        the single writer as the binding skeleton.  The latest write wins (a second
        set before the boundary simply replaces it)."""
        with self._lock:
            self._pending_template = template

    def take_template(self) -> dict | None:
        """The synthesizer's boundary consume (one shot)."""
        with self._lock:
            template = self._pending_template
            self._pending_template = None
            return template

    def clear_template(self) -> None:
        """The rail's cancel: a previously-picked template is withdrawn
        (the write boundary consumes nothing -- the free outline stands)."""
        with self._lock:
            self._pending_template = None

    def set_shape(self, shape: str) -> bool:
        """The rail's output-structure shape flip (report|deck|direct): one
        PENDING output shape for the write boundary -- the synthesizer
        rebinds its slide/report dialect before the first section streams,
        and the "direct" sentinel (the reader's back-to-the-plain-answer
        pick) outranks the model's minted flip there.  Returns whether the
        pending value CHANGED (the control endpoint steers the researcher
        only on a real flip -- flip-flops must not burn guide queue
        slots)."""
        with self._lock:
            changed = self._pending_shape != shape
            self._pending_shape = shape
            return changed

    def peek_shape(self) -> str | None:
        """The NON-destructive observation of the pending shape -- the
        research lane's set_deliverable dispatcher consults it so a
        route-skeleton run already taken back to the direct answer stops
        answering "the structure does not change" (and stops letting a
        dialect flip overwrite the reader's pending direct)."""
        with self._lock:
            return self._pending_shape

    def take_shape(self) -> str | None:
        """The synthesizer's boundary consume (one shot)."""
        with self._lock:
            shape = self._pending_shape
            self._pending_shape = None
            return shape


class Subscription:  # pylint: disable=too-few-public-methods
    """One subscriber's live attachment: the backlog at subscribe time
    plus the queue the driver fans out to.  ``bytes`` is the queued
    payload the reader has not drained yet (the byte half of the
    subscriber bound); ``overflowed`` marks a subscriber the driver
    dropped -- its reader ends the stream at its next drain.  ``closed``
    means the finish sentinel was SEEN: the queue will never grow again,
    so a later pull answers at once instead of parking for its timeout
    (a drain that returned the lines queued ahead of the sentinel would
    otherwise leave the next pull waiting out the whole poll slice)."""

    def __init__(self, backlog: list[str], live: "queue.Queue[str | None]") -> None:
        self.backlog = backlog
        self.live = live
        self.bytes = 0
        self.overflowed = False
        self.closed = False


class RunHandle:
    """One hosted run: the seq-stamped line buffer, the subscriber set,
    the control box and the detach accounting.  One lock guards the lot
    -- every critical section is O(subscribers)."""

    def __init__(
        self, key: str, grace_seconds: float = GRACE_DEFAULT, linger: bool = True, terminal_ttl: float = TERMINAL_TTL
    ) -> None:
        self.key = key
        # how long the finished handle stays fetchable (a late attach)
        self.terminal_ttl = terminal_ttl
        self.control = ControlBox()
        self.grace_seconds = grace_seconds
        # THE RUN-TO-COMPLETION DEFAULT: a linger run ignores the detach
        # grace entirely -- a closed tab does not wrap it, it researches
        # until the ledger closes (or the stall/runaway guards end it).
        # Only the explicit directives (stop / wrap) end it early; the
        # settle still lands in the journal for the late collector.
        self.linger = linger
        # the durable shadow (optional): called with ``(seq, line)`` for
        # every published event AFTER the lock -- the replay line (the
        # browser mirror's img bytes already stripped), so a journal is a
        # byte-verbatim attach backlog.  Wired by the search route.
        self.journal: t.Callable[[int, str], None] | None = None
        # the structured steer's state-side reaction (optional): called
        # with the steer's meta dict when a meta-carrying steer DRAINS at
        # the round boundary -- the direct-answer pick's withdrawal clears
        # the route skeleton for the remaining rounds.  Wired by the
        # search route; fail-open (directives() guards it).
        self.on_steer: t.Callable[[dict], None] | None = None
        self._lock = threading.Lock()
        self._lines: list[str] = []
        self._subs: dict[int, Subscription] = {}
        self._sub_seq = 0
        self._seq = 0
        self._settled = False
        self._settled_at = 0.0
        self._finished = False
        self._detached_at: float | None = None
        self._wrap = False

    @property
    def settled(self) -> bool:
        with self._lock:
            return self._settled

    @property
    def finished(self) -> bool:
        with self._lock:
            return self._finished

    @property
    def last_seq(self) -> int:
        """The seq of the most recently published line (the store
        projection stamps it onto the persisted event for replay dedup)."""
        with self._lock:
            return self._seq

    def publish(self, event: dict[str, t.Any]) -> str:
        """Seq-stamp one wire event, encode it once and fan it out.  The
        buffer keeps EVERY line (settle and the late tail alike) -- a
        late attach replays the true ending, not just the head.  The
        browser mirror's ``img`` frames are LIVE-ONLY: live subscribers
        get the volatile JPEG, the buffer keeps the slimmed line (a
        ``wait_user`` window emits a frame every ~2s for minutes -- a
        reattach replaying hundreds of base64 payloads was pure waste,
        and the client's evt-log persistence drops the bytes for the
        same reason).  The wired journal receives the slimmed line
        outside the lock -- a durable shadow of the attach backlog, minus
        the text deltas (``EPHEMERAL``: the entry's ``close`` carries
        them)."""
        seq: int
        replay: str
        with self._lock:
            self._seq += 1
            seq = self._seq
            line = wire.encode({**event, "seq": self._seq})
            replay = _replay_line(event, line)
            self._lines.append(replay)
            if event.get("e") == "settle":
                self._settled = True
                self._settled_at = time.monotonic()
            size = len(line)
            for name, sub in list(self._subs.items()):
                if sub.live.qsize() >= SUBSCRIBER_MAX_LINES or sub.bytes + size > SUBSCRIBER_MAX_BYTES:
                    # the reader stopped draining: drop it here (the
                    # sentinel wakes it and its stream ends) instead of
                    # buffering the run's whole tail
                    self._drop(name, sub)
                    continue
                sub.bytes += size
                sub.live.put(line)
        if self.journal is not None and event.get("e") not in EPHEMERAL:
            try:
                self.journal(seq, replay)
            except Exception:  # pylint: disable=broad-except
                logger.warning("zjsearch run host: journal append failed for run %s", self.key[:8], exc_info=True)
                self.journal = None
        return line

    def _drop(self, name: int, sub: Subscription) -> None:
        """Detach one stalled subscriber (the caller holds the lock): out
        of the fan-out, marked overflowed and woken -- the lines queued
        ahead of the sentinel still reach its reader."""
        del self._subs[name]
        sub.overflowed = True
        sub.live.put(_DONE)

    def subscribe(self, after_seq: int = 0) -> Subscription:
        """Attach: backlog after ``after_seq`` plus a live queue, under
        one lock (no line is missed or duplicated between snapshot and
        fan-out).  A fresh subscriber clears the detach clock.  A handle
        that already finished hands the late attacher the sentinel at
        once, so its reader never sits out a poll slice."""
        with self._lock:
            self._sub_seq += 1
            sub = Subscription(list(self._lines[after_seq:]), queue.Queue())
            self._subs[self._sub_seq] = sub
            self._detached_at = None
            if self._finished:
                sub.live.put(_DONE)
        return sub

    def unsubscribe(self, sub: Subscription) -> None:
        with self._lock:
            for name, registered in list(self._subs.items()):
                if registered is sub:
                    del self._subs[name]
            if not self._subs and not self._settled and self._detached_at is None:
                self._detached_at = time.monotonic()

    def heartbeat(self) -> str:
        """The quiet-channel line a subscriber emits on a silent stream:
        NOT a timeline op (it never passes the closed wire set, the
        journal or the projection -- it is yielded straight into the
        response), just a transport frame the client's fold ignores
        while its watchdog counts it as liveness.  ``touch()`` rides it:
        an attached reader keeps the detach grace alive exactly like the
        POST keepalive, so a backgrounded tab whose socket died is the
        only thing the POST lane still proves."""
        self.touch()
        return '{"e":"hb"}\n'

    def pull(self, sub: Subscription, timeout: float = POLL_SLICE) -> list[str]:
        """Blocking drain of one subscriber's queue (up to the timeout --
        returns whatever arrived).  The finish sentinel ends the drain:
        the lines queued ahead of it are returned first.  The drained
        payload leaves the subscriber's byte account.  Seeing the sentinel
        closes the subscription: the lines ahead of it are returned, and
        every later pull answers ``[]`` at once."""
        if sub.closed:
            return []
        try:
            line = sub.live.get(timeout=timeout)
        except queue.Empty:
            return []
        if line is _DONE:
            sub.closed = True
            return []
        lines = [line]
        sub.bytes -= len(line)
        while True:
            try:
                line = sub.live.get_nowait()
            except queue.Empty:
                return lines
            if line is _DONE:
                sub.closed = True
                return lines
            lines.append(line)
            sub.bytes -= len(line)

    def stream(self, after_seq: int = 0, idle_cap: float = 300.0) -> t.Iterator[str]:
        """The subscription as a response iterator: backlog, then live
        lines, until the driver finishes (the late tail AFTER the settle
        flows through too).  Each drain is yielded as ONE chunk -- the
        consumer is an NDJSON reader, so chunk boundaries are invisible
        to it and one socket write per batch replaces one per line.  An
        overflowed subscriber ends here (its client reattaches).  The
        idle cap only fires on a driver that died without its guaranteed
        finish -- defensive, not policy."""
        sub = self.subscribe(after_seq)
        idle = 0.0
        quiet = 0.0
        try:
            if sub.backlog:
                yield "".join(sub.backlog)
            while True:
                lines = self.pull(sub, POLL_SLICE)
                if lines:
                    idle = 0.0
                    quiet = 0.0
                    yield "".join(lines)
                    continue
                if sub.overflowed:
                    logger.info("zjsearch run host: dropped a stalled subscriber on run %s", self.key[:8])
                    return
                if self.finished:
                    return
                idle += POLL_SLICE
                quiet += POLL_SLICE
                if quiet >= HEARTBEAT_S:
                    # the heartbeat resets ONLY the quiet clock: the idle
                    # cap still counts real silence -- a driver that died
                    # without its finish keeps tripping it (the cap stays
                    # meaningful beside the heartbeats)
                    quiet = 0.0
                    yield self.heartbeat()
                if idle >= idle_cap:
                    logger.warning("zjsearch run host: subscription idle cap on run %s", self.key[:8])
                    return
        finally:
            self.unsubscribe(sub)

    def finish(self) -> None:
        """The driver's terminal flag: every event (settle + late tail)
        is published; subscribers may drain and exit.  The sentinel
        wakes every parked reader at once."""
        with self._lock:
            self._finished = True
            for sub in self._subs.values():
                sub.live.put(_DONE)

    def directives(self) -> list[dict[str, t.Any]]:
        """The loop's round-boundary control poll: an explicit user stop
        wins over wrap/grace, and the boundary's ONE steer drain rides
        along (both are terminal/steering for the research phase -- the
        stop skips the writer, the wrap walks into it).  A meta-carrying
        steer first notifies ``on_steer`` (the run's state-side reaction
        to its OWN structured controls -- the direct-answer pick's
        withdrawal clears the route skeleton while the research is still
        running; fail-open: a broken hook never blocks the drain)."""
        out: list[dict[str, t.Any]] = []
        if self.control.stopped():
            return [{"action": "stop"}]
        grace_wrap = self.grace_expired()
        if grace_wrap:
            self.control.wrap()
        if self._wrap or self.control.wrapping() or grace_wrap:
            out.append({"action": "wrap"})
        steer = self.control.poll_steer()
        if steer[0]:
            if steer[1] and self.on_steer is not None:
                try:
                    self.on_steer(steer[1])
                except Exception as exc:  # pylint: disable=broad-except
                    logger.warning("zjsearch run host: on_steer hook failed: %r", exc)
            out.append({"action": "steer", "text": steer[0], **(steer[1] or {})})
        return out

    def wrap(self) -> None:
        """The user's wrap-up: the run finishes its round, then
        walks into the writer with the material gathered -- the same
        graceful exit the detach grace takes.  Also sets the flag on the
        shared ControlBox so running subagent loops/pumps wrap at their next
        boundary instead of blocking the batch for minutes."""
        with self._lock:
            self._wrap = True
        self.control.wrap()

    def interrupt(self) -> tuple[str, str] | None:
        """The loop's mid-turn observation (see :py:meth:`ControlBox.interrupt`)."""
        return self.control.interrupt()

    def drain_steers(self) -> list[tuple[str, dict | None]]:
        """The guide lane's undelivered leftovers (visible discards)."""
        return self.control.drain_steers()

    def grace_expired(self) -> bool:
        with self._lock:
            if self.linger:
                # the background-completion contract: a closed tab never
                # wraps this run -- it researches to the ledger's closure
                return False
            return (
                not self._settled
                and not self._finished
                and self._detached_at is not None
                and (time.monotonic() - self._detached_at) >= self.grace_seconds
            )

    def touch(self) -> bool:
        """The keepalive heartbeat (the backgrounded tab's proof of life):
        answers whether the run is still live (``False`` ends the
        client's beating).  Under the linger default the detach clock it
        restarts is dormant -- the run's life no longer depends on
        anyone watching; the beats double as the client watchdog's
        fresh-connection verdicts."""
        with self._lock:
            if self._settled or self._finished:
                return False
            self._detached_at = time.monotonic()
            return True

    def terminal_expired(self, now: float) -> bool:
        with self._lock:
            return self._finished and self._settled and now - self._settled_at >= self.terminal_ttl

    def control_state(self) -> dict[str, t.Any]:
        """The pending control plane + run lifecycle flags (the reload
        state read -- the client restores steer chips and the structure
        pick, and learns a wrap/stop already landed)."""
        state = self.control.snapshot()
        with self._lock:
            state["wrap"] = self._wrap
            state["settled"] = self._settled
        return state


_HOSTS: dict[str, RunHandle] = {}
_HOSTS_LOCK = threading.Lock()


def register(
    grace_seconds: float = GRACE_DEFAULT, linger: bool = True, terminal_ttl: float = TERMINAL_TTL
) -> RunHandle:
    """Mint a run key and admit the handle (the sweep piggybacks here --
    registration is the one moment every run passes through).  A short,
    frequent run (the AI Overview) passes a shorter ``terminal_ttl``: its
    handle leaves as soon as a late attach could no longer matter."""
    sweep()
    handle = RunHandle(secrets.token_urlsafe(16), grace_seconds, linger=linger, terminal_ttl=terminal_ttl)
    with _HOSTS_LOCK:
        _HOSTS[handle.key] = handle
    return handle


def get(key: str) -> RunHandle | None:
    with _HOSTS_LOCK:
        return _HOSTS.get(key)


def sweep() -> None:
    """Drop finished handles past the terminal TTL (a late attach after
    that falls back to the knowledge base's replay -- the storage
    question it always was)."""
    now = time.monotonic()
    with _HOSTS_LOCK:
        for key in [key for key, handle in _HOSTS.items() if handle.terminal_expired(now)]:
            del _HOSTS[key]
