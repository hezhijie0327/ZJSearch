# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The entry clock's tok/s emission: ``close`` carries the turns' token
sum and the summed generation windows -- the client's out/gen_ms pair."""

import unittest
from unittest import mock

from searx.zjsearch.ai.agent import loop
from searx.zjsearch.ai.agent.loop import _Run


class FakeStream:
    """One turn's canned stream: think + say deltas, then the finish meta."""

    def __init__(self, events, usage=None, model="m"):
        self._events = list(events)
        finish = {"finish": "stop", "model": model}
        if usage is not None:
            finish["usage"] = usage
        self._events.append(("finish", finish))

    def wait_event(self, _timeout):
        if self._events:
            return self._events.pop(0)
        return ("end", None)

    def cancel(self):
        pass


def consume(run, stream):
    with mock.patch.object(loop, "LlmStream", return_value=stream):
        gen = run.stream_turn(1, [], with_tools=False)
        try:
            for _event in gen:
                pass
        except StopIteration:
            pass


class TokClockTest(unittest.TestCase):
    def test_usage_folds_into_the_close(self):
        run = _Run({}, 5.0, 30.0)
        consume(
            run,
            FakeStream(
                [("delta", "hello")],
                usage={"input": 1200, "output": 90, "cached": 1000},
            ),
        )
        close = run.close_event(1)
        self.assertEqual(close["tok"], {"in": 1200, "out": 90, "cached": 1000})

    def test_two_turns_accumulate(self):
        run = _Run({}, 5.0, 30.0)
        consume(run, FakeStream([("delta", "one")], usage={"input": 500, "output": 30}))
        consume(
            run,
            FakeStream([("delta", "two")], usage={"input": 400, "output": 20, "thoughts": 5}),
        )
        close = run.close_event(1)
        self.assertEqual(close["tok"]["out"], 50)
        self.assertEqual(close["tok"]["in"], 900)
        self.assertEqual(close["tok"]["thoughts"], 5)

    def test_generation_window_is_the_deltas_span(self):
        # scripted clock: both deltas at t=100.0, the turn ends at 100.5 --
        # gen_ms is the 500ms window, first_ms the time to the first delta
        run = _Run({}, 5.0, 30.0)
        clock = iter([99.0, 100.0, 100.0, 100.5, 200.0])
        with (
            mock.patch.object(loop.time, "monotonic", side_effect=lambda: next(clock)),
            mock.patch.object(loop, "LlmStream", return_value=FakeStream([("delta", "x")])),
        ):
            run.open_event(1, "research")
            gen = run.stream_turn(1, [], with_tools=False)
            try:
                for _ in gen:
                    pass
            except StopIteration:
                pass
        close = run.close_event(1)
        self.assertEqual(close["gen_ms"], 500)
        self.assertEqual(close["first_ms"], 1000)

    def test_silent_or_instant_turn_emits_neither(self):
        run = _Run({}, 5.0, 30.0)
        consume(run, FakeStream([], usage=None))
        close = run.close_event(1)
        self.assertNotIn("tok", close)
        self.assertNotIn("gen_ms", close)
        self.assertNotIn("first_ms", close)
        # an instant stream's window rounds to 0ms -- honestly omitted
        consume(run, FakeStream([("delta", "x")], usage={"input": 10, "output": 2}))
        close = run.close_event(1)
        self.assertEqual(close["tok"]["out"], 2)
        self.assertNotIn("gen_ms", close)

    def test_open_event_resets_the_clock(self):
        run = _Run({}, 5.0, 30.0)
        consume(run, FakeStream([("delta", "one")], usage={"input": 500, "output": 30}))
        run.open_event(2, "research")
        self.assertEqual(run._tok, {"in": 0, "out": 0, "cached": 0, "thoughts": 0})
        self.assertEqual(run._gen_ms, 0.0)
        close = run.close_event(2)
        self.assertNotIn("tok", close)



class WriterTokClockTest(unittest.TestCase):
    def test_writer_close_carries_tok_matching_the_tally(self):
        class WriteStream:
            def __init__(self):
                self._events = [
                    ("think", "considering"),
                    ("delta", "the answer"),
                    ("finish", {"finish": "stop", "model": "m", "usage": {"input": 800, "output": 75}}),
                ]

            def next_event(self, _timeout):
                if self._events:
                    return self._events.pop(0)
                return ("end", None)

            def cancel(self):
                pass

        run = _Run({}, 5.0, 30.0)
        clock = [100.0]

        def tick():
            clock[0] += 0.01
            return clock[0]

        with (
            mock.patch.object(loop.time, "monotonic", side_effect=tick),
            mock.patch.object(loop, "LlmStream", return_value=WriteStream()),
        ):
            events = list(loop._write_turn(run, [], None, None))  # pylint: disable=protected-access
        close = next(e for e in events if e.get("e") == "close")
        self.assertEqual(close["tok"], {"in": 800, "out": 75})
        self.assertEqual(run.tally.usage["output"], close["tok"]["out"])
        self.assertIn("gen_ms", close)


if __name__ == "__main__":
    unittest.main()
