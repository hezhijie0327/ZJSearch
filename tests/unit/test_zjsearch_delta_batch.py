# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The text-delta batching window on the LLM stream bridge: the turn's
leading delta relays immediately (the time-to-first-token never pays
the window), same-channel deltas arriving within 100 ms fold into one
event, and a structural event pulled mid-window is held for the next
call -- never dropped, never reordered."""

import queue
import time
import typing as t
import unittest

from searx.zjsearch.ai.llm.streaming import LlmStream


def bare_stream(*queued: "tuple[str, t.Any]") -> LlmStream:
    """A consumer-side LlmStream without the pump: the canned events sit
    in the queue (the pump side is not under test)."""
    stream = LlmStream.__new__(LlmStream)  # pylint: disable=protected-access
    stream.events = queue.Queue()
    stream.ledger = None
    stream._held = None  # pylint: disable=protected-access
    stream._leading_relayed = False  # pylint: disable=protected-access
    stream.cancel = lambda: None  # the tests never cancel a real task
    for event in queued:
        stream.events.put(event)
    return stream


class DeltaBatchTest(unittest.TestCase):
    """The window's contract, event by event."""

    def test_leading_delta_is_immediate(self):
        stream = bare_stream(("think", "a"), ("think", "b"), ("end", None))
        began = time.monotonic()
        kind, payload = stream.next_event(1.0)
        self.assertEqual((kind, payload), ("think", "a"))
        # the leading delta pays no window: well under the 100 ms batch
        self.assertLess(time.monotonic() - began, 0.05)

    def test_burst_folds_into_one_event(self):
        stream = bare_stream(("think", "a"), ("think", "b"), ("think", "c"), ("end", None))
        self.assertEqual(stream.next_event(1.0), ("think", "a"))
        kind, payload = stream.next_event(1.0)
        # the structural end was pulled mid-window and is held, so the
        # window closed instantly instead of waiting out its 100 ms
        self.assertEqual((kind, payload), ("think", "bc"))
        self.assertEqual(stream.next_event(1.0), ("end", None))

    def test_answer_channel_batches_the_same_way(self):
        stream = bare_stream(
            ("delta", "x"),
            ("delta", "y"),
            ("finish", {"finish": "stop"}),
            ("end", None),
        )
        self.assertEqual(stream.next_event(1.0), ("delta", "x"))
        self.assertEqual(stream.next_event(1.0), ("delta", "y"))
        self.assertEqual(stream.next_event(1.0), ("finish", {"finish": "stop"}))
        self.assertEqual(stream.next_event(1.0), ("end", None))

    def test_structural_event_is_held_in_order(self):
        stream = bare_stream(("think", "a"), ("think", "b"), ("tool_calls", [{"id": 1}]), ("end", None))
        self.assertEqual(stream.next_event(1.0), ("think", "a"))
        # the window opens on the second delta and stops at the tool
        # calls; they ride the NEXT call, in order
        self.assertEqual(stream.next_event(1.0), ("think", "b"))
        self.assertEqual(stream.next_event(1.0), ("tool_calls", [{"id": 1}]))
        self.assertEqual(stream.next_event(1.0), ("end", None))

    def test_other_channel_ends_the_window(self):
        stream = bare_stream(("think", "a"), ("think", "b"), ("delta", "say"), ("end", None))
        self.assertEqual(stream.next_event(1.0), ("think", "a"))
        self.assertEqual(stream.next_event(1.0), ("think", "b"))
        self.assertEqual(stream.next_event(1.0), ("delta", "say"))
        self.assertEqual(stream.next_event(1.0), ("end", None))

    def test_quiet_window_closes_within_the_budget(self):
        stream = bare_stream(("think", "a"), ("think", "b"))
        self.assertEqual(stream.next_event(1.0), ("think", "a"))
        began = time.monotonic()
        kind, payload = stream.next_event(1.0)
        # nothing follows the burst: the window closes by itself
        self.assertEqual((kind, payload), ("think", "b"))
        self.assertLess(time.monotonic() - began, 0.3)

    def test_wait_event_batches_and_reports_timeout(self):
        stream = bare_stream(("delta", "x"), ("delta", "y"))
        self.assertEqual(stream.wait_event(1.0), ("delta", "x"))
        self.assertEqual(stream.wait_event(1.0), ("delta", "y"))
        self.assertEqual(stream.wait_event(0.01), ("timeout", None))

    def test_idle_timeout_contract_untouched(self):
        stream = bare_stream()
        self.assertEqual(stream.next_event(0.01), ("error", "LLM stream idle timeout"))


if __name__ == "__main__":
    unittest.main()
