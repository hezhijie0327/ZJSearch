# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The background compaction precompute: the auto summary starts on a
worker thread once the context climbs into the headroom below the
threshold, and the boundary that actually crosses applies the ready
result WITHOUT a model call -- a stale, failed or unfinished precompute
falls back to the synchronous pass."""

import json
import threading
import unittest
from unittest import mock

from searx.zjsearch.ai.agent import compact


def round_messages(start: int, rounds: int) -> list[dict]:
    """``rounds`` tool rounds starting at ``start`` (one group each,
    ~2000 estimated tokens apiece)."""
    messages: list[dict] = []
    for index in range(start, start + rounds):
        messages.append(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": f"c{index}",
                        "type": "function",
                        "function": {
                            "name": "search_web",
                            "arguments": json.dumps({"query": f"round {index}"}),
                        },
                    }
                ],
            }
        )
        messages.append(
            {
                "role": "tool",
                "name": "search_web",
                "tool_call_id": f"c{index}",
                "content": "x" * 6000 + f" body {index}",
            }
        )
    return messages


def conversation(rounds: int) -> list[dict]:
    """A research conversation: stable prefix + ``rounds`` tool rounds."""
    return [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "research question"},
        *round_messages(0, rounds),
    ]


def make_compactor(threshold: int = 9000) -> compact.Compactor:
    compactor = compact.Compactor({}, compact_state=None, tally=None)
    compactor.enabled = True
    compactor.threshold = threshold
    compactor.context_window = threshold + 4000
    compactor.keep_rounds = 1
    compactor.retain_target = 0
    compactor.micro_keep_rounds = 5
    compactor.min_savings_tokens = 10
    compactor.summary_max_tokens = 2000
    return compactor


def wait_done(compactor: compact.Compactor, timeout: float = 5.0) -> None:
    pre = compactor._precompute  # pylint: disable=protected-access
    assert pre is not None and pre.thread is not None
    pre.thread.join(timeout=timeout)
    assert pre.done


class PrecomputeTest(unittest.TestCase):
    """The ready result applies; everything else falls back."""

    def test_ready_precompute_applies_without_a_second_call(self):
        compactor = make_compactor()
        compactor.tally = mock.Mock()
        messages = conversation(4)  # ~8000 est. tokens: in the band, below the threshold
        fake = mock.Mock(side_effect=lambda _cfg, _messages: ("PRE-SUMMARY", {"usage": {"input": 7}}))
        with mock.patch.object(compact, "_complete_text", fake):
            list(compactor.maybe_compact(messages, next_round=1))
            wait_done(compactor)
            grow = round_messages(4, 1)  # one executed round: ~10000, the threshold crosses
            messages.extend(grow)
            events = list(compactor.maybe_compact(messages, next_round=1))
        # the precompute served the trigger: no second model call
        self.assertEqual(fake.call_count, 1)
        committed = [event for event in events if event.get("e") == "compact" and event.get("trigger") == "auto"]
        self.assertEqual(len(committed), 1)
        self.assertEqual(committed[0]["summary"], "PRE-SUMMARY")
        self.assertEqual(compactor.tally.absorb.call_count, 1)
        joined = json.dumps(messages)
        self.assertIn("PRE-SUMMARY", joined)
        self.assertIn("body 4", joined)  # the kept round stays verbatim
        self.assertNotIn("body 0", joined)  # the dropped rounds' bodies left

    def test_stale_precompute_falls_back_to_the_sync_pass(self):
        compactor = make_compactor()
        messages = conversation(4)
        replies = iter([("PRE-SUMMARY", None), ("SYNC-SUMMARY", None)])
        fake = mock.Mock(side_effect=lambda _cfg, _messages: next(replies))
        with mock.patch.object(compact, "_complete_text", fake):
            list(compactor.maybe_compact(messages, next_round=1))
            wait_done(compactor)
            messages.extend(round_messages(4, 2))  # two rounds past the snapshot: 5 dropped > 4 covered
            list(compactor.maybe_compact(messages, next_round=1))
        self.assertEqual(fake.call_count, 2)  # the fresh synchronous call ran
        self.assertIn("SYNC-SUMMARY", json.dumps(messages))

    def test_failed_precompute_falls_back_to_the_sync_pass(self):
        compactor = make_compactor()
        messages = conversation(4)
        replies = iter([RuntimeError("provider down"), ("SYNC-SUMMARY", None)])

        def fake(_cfg, _messages):
            item = next(replies)
            if isinstance(item, Exception):
                raise item
            return item

        with mock.patch.object(compact, "_complete_text", mock.Mock(side_effect=fake)):
            list(compactor.maybe_compact(messages, next_round=1))
            wait_done(compactor)
            self.assertEqual(compactor.consecutive_failures, 1)
            messages.extend(round_messages(4, 1))
            list(compactor.maybe_compact(messages, next_round=1))
        self.assertIn("SYNC-SUMMARY", json.dumps(messages))

    def test_unfinished_precompute_joins_bounded_then_falls_back(self):
        compactor = make_compactor()
        messages = conversation(4)
        gate = threading.Event()
        calls = {"n": 0}

        def fake(_cfg, _messages):
            calls["n"] += 1
            if calls["n"] == 1:
                gate.wait(timeout=5)
                return ("SLOW", None)
            return ("SYNC-SUMMARY", None)

        with (
            mock.patch.object(compact, "_complete_text", mock.Mock(side_effect=fake)),
            mock.patch.object(compact, "PRECOMPUTE_JOIN_S", 0.2),
        ):
            list(compactor.maybe_compact(messages, next_round=1))  # the worker blocks in call 1
            messages.extend(round_messages(4, 1))
            events = list(compactor.maybe_compact(messages, next_round=1))  # join 0.2s, then the sync pass
        gate.set()
        pre = compactor._precompute  # pylint: disable=protected-access
        if pre is not None and pre.thread is not None:
            pre.thread.join(timeout=5)
        self.assertEqual(calls["n"], 2)
        self.assertIn("SYNC-SUMMARY", json.dumps(messages))
        # the slot was consumed at the trigger; the late worker's result is dropped
        self.assertTrue(pre is None or pre.done)
        committed = [event for event in events if event.get("e") == "compact" and event.get("trigger") == "auto"]
        self.assertEqual(len(committed), 1)

    def test_no_start_below_the_headroom(self):
        compactor = make_compactor(threshold=1_000_000)
        messages = conversation(4)
        with mock.patch.object(compact, "_complete_text", mock.Mock(side_effect=lambda _c, _m: ("S", None))):
            list(compactor.maybe_compact(messages, next_round=1))
        self.assertIsNone(compactor._precompute)  # pylint: disable=protected-access

    def test_slot_stays_taken_while_hovering_in_the_band(self):
        compactor = make_compactor()
        messages = conversation(4)
        fake = mock.Mock(side_effect=lambda _cfg, _messages: ("PRE", None))
        with mock.patch.object(compact, "_complete_text", fake):
            list(compactor.maybe_compact(messages, next_round=1))
            wait_done(compactor)
            list(compactor.maybe_compact(messages, next_round=1))
        # hovering in the band neither re-spends the call nor loses the slot
        self.assertEqual(fake.call_count, 1)
        pre = compactor._precompute  # pylint: disable=protected-access
        assert pre is not None
        self.assertEqual(pre.groups_covered, 4)


if __name__ == "__main__":
    unittest.main()
