# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``direct_answer`` control tool: the spec and sanitizer, and the
loop's interception -- a usable, SOLO call ends the research with the
submitted answer (no writer call); anything else reaches the executor.
The research turn is patched with canned outcomes, so no model runs."""

import json
import unittest
from unittest import mock

from searx.zjsearch.ai.agent import loop as engine_loop
from searx.zjsearch.ai.agent import wire
from searx.zjsearch.ai.api.routes.search import _direct_shape
from searx.zjsearch.ai.tools import direct_answer


def _call(name, **arguments):
    return {"name": name, "arguments": json.dumps(arguments)}


class _Turn:  # pylint: disable=too-few-public-methods
    """One canned ``stream_turn``: an iterator that yields nothing and
    RETURNS the tuple -- ``yield from`` hands that tuple back to the
    loop, exactly as the real turn does."""

    def __init__(self, turn):
        self.turn = turn

    def __iter__(self):
        return self

    def __next__(self):
        raise StopIteration(self.turn)


def _canned(turns):
    """Patch the research turn with canned outcomes: each is the tuple
    ``stream_turn`` returns -- ``(text, reasoning, calls, meta, outcome)``."""
    queue = iter(turns)

    def fake(self, entry, messages, with_tools):  # pylint: disable=unused-argument
        turn = next(queue, None)
        if turn is None:
            raise AssertionError("the canned turns ran out")
        return _Turn(turn)

    return mock.patch.object(engine_loop._Run, "stream_turn", fake)  # pylint: disable=protected-access


class DirectAnswerToolTest(unittest.TestCase):
    """The spec, the sanitizer and the route's hook."""

    def test_spec_asks_for_the_answer(self):
        spec = direct_answer.direct_answer_spec()
        self.assertEqual((spec["name"], spec["inputSchema"]["required"]), ("direct_answer", ["answer"]))
        self.assertIn("ONLY call", spec["description"])

    def test_parse_takes_the_answer(self):
        self.assertEqual(
            direct_answer.parse_direct_answer_call(_call("direct_answer", answer="  hi there ")), "hi there"
        )
        self.assertIsNone(direct_answer.parse_direct_answer_call(_call("direct_answer", answer="   ")))
        self.assertIsNone(direct_answer.parse_direct_answer_call({"name": "direct_answer", "arguments": "not json"}))
        long = direct_answer.parse_direct_answer_call(_call("direct_answer", answer="x" * 70_000))
        self.assertEqual(len(long), direct_answer.MAX_ANSWER_CHARS)

    def test_route_hook_only_one_tool(self):
        self.assertEqual(_direct_shape(_call("direct_answer", answer="ok")), "ok")
        self.assertIsNone(_direct_shape(_call("direct_answer", answer="")))
        self.assertIsNone(_direct_shape(_call("search_web", query="q")))


class DirectAnswerLoopTest(unittest.TestCase):
    """The real loop over canned research turns: the writer's transport
    is patched so a writer call would be visible."""

    def run_loop(self, turns, **kwargs):
        kwargs.setdefault("executor", mock.Mock(return_value=iter([])))
        with _canned(turns), mock.patch.object(engine_loop, "LlmStream") as transport:
            events = list(
                engine_loop.run(
                    {},
                    [{"role": "user", "content": "q"}],
                    tools=[direct_answer.direct_answer_spec()],
                    max_rounds=3,
                    direct_answer_of=_direct_shape,
                    **kwargs,
                )
            )
        return events, transport

    def test_solo_call_ends_with_answer(self):
        writer = mock.Mock()
        executor = mock.Mock(return_value=iter([]))
        events, transport = self.run_loop(
            [("", "", [_call("direct_answer", answer="**你好**")], {}, "ok")], writer=writer, executor=executor
        )
        kinds = [event["e"] for event in events]
        # the research turn records its row, then the write entry streams
        # the submitted text and the run settles -- no writer, no executor
        self.assertEqual(
            [kind for kind in kinds if kind not in ("ctx",)],
            ["phase", "open", "calls", "call", "close", "phase", "open", "answer", "close", "settle"],
        )
        settle_call = events[kinds.index("call")]
        self.assertEqual((settle_call["status"], settle_call["chars"]), ("ok", 6))
        self.assertEqual(events[kinds.index("answer")]["t"], "**你好**")
        # the durable boundary: the write entry's close carries the text
        self.assertEqual(events[kinds.index("close", kinds.index("answer"))]["answer"], "**你好**")
        self.assertEqual(events[-1]["status"], "done")
        writer.assert_not_called()
        executor.assert_not_called()
        transport.assert_not_called()

    def test_solo_call_takes_boundary(self):
        # a steer queued during the answer turn is discarded VISIBLY at the
        # write boundary, exactly as before a writer turn
        control = mock.Mock()
        control.interrupt = None
        control.directives.return_value = []
        control.drain_steers.return_value = [("更正式一点", {})]
        events, _ = self.run_loop([("", "", [_call("direct_answer", answer="好")], {}, "ok")], control=control)
        steers = [event for event in events if event["e"] == "steer"]
        self.assertEqual([(steer["text"], steer["status"]) for steer in steers], [("更正式一点", "discarded")])
        self.assertEqual(events[-1]["status"], "done")

    def test_stray_fence_never_shows(self):
        answer = '周三下午在体育馆。\n\n```related\n{"title": "活动时间", "questions": ["要自带纸吗？"]}\n```\n'
        events, _ = self.run_loop([("", "", [_call("direct_answer", answer=answer)], {}, "ok")])
        text = "".join(event["t"] for event in events if event["e"] == "answer")
        self.assertNotIn("related", text)
        self.assertEqual([event["items"] for event in events if event["e"] == "related"], [["要自带纸吗？"]])
        self.assertEqual([event["text"] for event in events if event["e"] == "title"], ["活动时间"])

    def test_mixed_batch_hits_executor(self):
        executor = mock.Mock(return_value=iter([]))
        events, transport = self.run_loop(
            [
                ("", "", [_call("direct_answer", answer="x"), _call("search_web", query="q")], {}, "ok"),
                ("", "", [], {}, "ok"),
            ],
            executor=executor,
            synthesizer=lambda tally: iter([wire.settle("done")]),
        )
        self.assertEqual([call["name"] for call in executor.call_args.args[0]], ["direct_answer", "search_web"])
        self.assertNotIn("answer", [event["e"] for event in events])
        transport.assert_not_called()

    def test_empty_answer_reaches_exec(self):
        executor = mock.Mock(return_value=iter([]))
        events, _ = self.run_loop(
            [("", "", [_call("direct_answer", answer=" ")], {}, "ok"), ("", "", [], {}, "ok")],
            executor=executor,
            synthesizer=lambda tally: iter([wire.settle("done")]),
        )
        self.assertEqual(len(executor.call_args.args[0]), 1)
        self.assertNotIn("answer", [event["e"] for event in events])

    def test_absent_hook_is_inert(self):
        # a caller that wires no hook (the overview's zero-tool loop has
        # none) never intercepts: the call is an ordinary tool call
        executor = mock.Mock(return_value=iter([]))
        with _canned([("", "", [_call("direct_answer", answer="x")], {}, "ok"), ("", "", [], {}, "ok")]):
            events = list(
                engine_loop.run(
                    {},
                    [{"role": "user", "content": "q"}],
                    tools=[direct_answer.direct_answer_spec()],
                    executor=executor,
                    max_rounds=3,
                    synthesizer=lambda tally: iter([wire.settle("done")]),
                )
            )
        self.assertEqual(len(executor.call_args.args[0]), 1)
        self.assertNotIn("answer", [event["e"] for event in events])


if __name__ == "__main__":
    unittest.main()
