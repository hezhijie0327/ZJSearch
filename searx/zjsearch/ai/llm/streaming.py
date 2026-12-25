# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The queue bridge from the shared network event loop to the WSGI thread.

:py:class:`LlmStream` starts the SDK's pump coroutine on the shared
loop and hands the consumer a synchronous ``next_event`` pull.  Abandoned
streams (client disconnect, idle timeout) are cancelled towards the loop,
so no request outlives its consumer.
"""

import asyncio
import logging
import queue
import time
import typing as t

from searx.network.client import get_loop

from . import accounts
from .sdk import resolve

logger = logging.getLogger(__name__)

DELTA_WINDOW_S = 0.1
"""The text-delta batching window: same-channel deltas arriving within
100 ms of the turn's leading delta fold into ONE event.  Wire lines and
client folds drop from ~30-100/s to ~10/s on a streaming turn -- the
durable boundary made deltas live-only, so nothing durable reads them
one by one any more.  The leading delta always relays at once: the
time-to-first-token must not pay the window (the plan's D3 contract)."""


async def _llm_pump(
    cfg: dict[str, t.Any],
    messages: list[dict[str, t.Any]],
    events: "queue.Queue[tuple[str, t.Any]]",
    relay_reasoning: bool = False,
    tools: list[dict[str, t.Any]] | None = None,
) -> None:
    """Drive the SDK's stream and relay it into ``events``; runs on the
    shared network event loop (see :py:class:`LlmStream`).  SDK client
    construction and request errors land as ("error", ...) events; the pump
    always ends with ("end", None).  A clean stream carries one
    ("finish", {"finish", "usage"}) meta event right before the end."""
    try:
        await resolve(cfg).pump(messages, events, relay_reasoning, tools)
    except Exception as exc:  # pylint: disable=broad-except
        logger.warning("zjsearch_ai: LLM stream error: %s: %s", type(exc).__name__, str(exc)[:300])
        events.put(("error", f"{type(exc).__name__}: {exc}"))
    finally:
        events.put(("end", None))


class LlmStream:
    """Queue bridge from the shared network event loop to the WSGI thread:
    the pump coroutine pushes events, :py:meth:`next_event` pulls them
    synchronously.  Abandoned streams (client disconnect, idle timeout) are
    cancelled towards the loop, so no request outlives its consumer.

    ``ledger`` (the run's spend ledger) binds the stream's USAGE CAPTURE:
    a bound stream folds the finish meta into the gates bucket as the
    event passes through -- the Sdk wrapper's capture doctrine, stream
    shaped (the plain-streaming fallback of ``llm.jsongate``).  UNBOUND
    streams -- the loop's own turns -- stay with their Tally: the loop
    reads the same finish meta into the run's usage, a fold here would
    double-count."""

    def __init__(
        self,
        cfg: dict[str, t.Any],
        messages: list[dict[str, t.Any]],
        relay_reasoning: bool = False,
        tools: list[dict[str, t.Any]] | None = None,
        ledger: t.Any = None,
    ):
        self.events: "queue.Queue[tuple[str, t.Any]]" = queue.Queue()
        self.loop = get_loop()
        self.ledger = ledger
        # the delta batching state (consumer-thread only): the turn's
        # first delta relays immediately, later ones ride the window; a
        # structural event pulled mid-window is held for the next call
        # -- never dropped, never reordered
        self._held: "tuple[str, t.Any] | None" = None
        self._leading_relayed = False
        self.task = asyncio.run_coroutine_threadsafe(
            _llm_pump(cfg, messages, self.events, relay_reasoning, tools), self.loop
        )

    def _pull(self, timeout: float) -> "tuple[str, t.Any] | None":
        """One raw queue pull honouring the one-slot pushback; ``None``
        when the budget elapsed quietly."""
        if self._held is not None:
            held, self._held = self._held, None
            return held
        try:
            return self.events.get(timeout=timeout)
        except queue.Empty:
            return None

    def _coalesce(self, kind: str, payload: t.Any) -> "tuple[str, t.Any]":
        """The batching window over one pulled event: text deltas fold,
        everything else passes through untouched (the held structural
        event rides the NEXT pull, in order)."""
        if kind not in ("delta", "think"):
            return kind, payload
        text = str(payload or "")
        if not self._leading_relayed:
            self._leading_relayed = True
            return kind, text
        window_end = time.monotonic() + DELTA_WINDOW_S
        while True:
            remaining = window_end - time.monotonic()
            if remaining <= 0:
                return kind, text
            pulled = self._pull(remaining)
            if pulled is None:
                return kind, text
            kind2, payload2 = pulled
            if kind2 != kind:
                self._held = (kind2, payload2)
                return kind, text
            text += str(payload2 or "")

    def _fold_usage(self, kind: str, payload: t.Any) -> None:
        """One passing finish event into the bound ledger (no-op when
        unbound or the meta carries no usage -- an endpoint that reports
        nothing has nothing to fold)."""
        if self.ledger is None or kind != "finish":
            return
        meta = payload if isinstance(payload, dict) else {}
        usage = meta.get("usage")
        if isinstance(usage, dict):
            accounts.record_spend(
                self.ledger,
                "gates",
                input=int(usage.get("input") or 0),
                output=int(usage.get("output") or 0),
            )

    def next_event(self, timeout: float) -> tuple[str, str | None]:
        pulled = self._pull(timeout)
        if pulled is None:
            logger.warning("zjsearch_ai: LLM stream idle timeout")
            return ("error", "LLM stream idle timeout")
        kind, payload = self._coalesce(*pulled)
        if kind == "error":
            logger.warning("zjsearch_ai: LLM stream error: %s", payload)
        self._fold_usage(kind, payload)
        if kind not in ("delta", "think"):
            self.cancel()
        return (kind, payload)

    def wait_event(self, timeout: float) -> tuple[str, t.Any]:
        """One BOUNDED wait with no semantics attached: ``("timeout",
        None)`` when the slice elapsed quietly -- no idle accounting, no
        auto-cancel (the caller accumulates the budget; that is what
        makes sub-second slicing safe).  The research turn uses this to
        observe the run's stop flag between slices without weakening
        :py:meth:`next_event`'s idle-timeout contract.  Text deltas ride
        the batching window (see :func:`DELTA_WINDOW_S`); a structural
        event pulled mid-window is delivered on the next call."""
        pulled = self._pull(timeout)
        if pulled is None:
            return ("timeout", None)
        kind, payload = self._coalesce(*pulled)
        self._fold_usage(kind, payload)
        return (kind, payload)

    def cancel(self) -> None:
        if not self.task.done():
            self.loop.call_soon_threadsafe(self.task.cancel)
