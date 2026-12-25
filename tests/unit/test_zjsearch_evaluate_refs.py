# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``evaluate`` tool's by-reference lane: gathered sources named by
[n] join the judged state (the model pastes no evidence), and the
settlement carries the numbers it judged."""

import json
import unittest
from unittest import mock

from searx.zjsearch.ai.llm import decision
from searx.zjsearch.ai.tasks.search.corpus import Corpus
from searx.zjsearch.ai.tasks.search.executor import Searches
from searx.zjsearch.ai.tools import attach_sources, evaluate, parse_evaluate_call


def corpus_with_sources():
    """A run corpus holding two gathered sources under [1] and [2] -- one
    read page split into two chunks, one result snippet."""
    corpus = Corpus()
    corpus.add("fold one holds six seconds", ref_n=1, title="滑翔形实测", url="https://lab.example.org/folds")
    corpus.add("fold one averages fifteen metres", ref_n=1, title="滑翔形实测", url="https://lab.example.org/folds")
    corpus.add("80g paper\nflies 1.8 m farther", ref_n=2, title="纸张克重", url="https://lab.example.org/weight")
    return corpus


class AttachSourcesTest(unittest.TestCase):
    """The excerpts lane over a stub corpus."""

    def test_attaches_named_sources(self):
        corpus = corpus_with_sources()
        state, attached = attach_sources("claim: the glide fold holds 6 s", [1, 2, 9], corpus.texts_for)
        self.assertEqual(attached, [1, 2])
        self.assertIn("claim: the glide fold holds 6 s", state)
        self.assertIn(
            "[1] 滑翔形实测\nhttps://lab.example.org/folds\nfold one holds six seconds\nfold one averages", state
        )
        self.assertIn("[2] 纸张克重\nhttps://lab.example.org/weight\n80g paper", state)
        self.assertNotIn("[9]", state)

    def test_state_optional(self):
        state, attached = attach_sources("", [2], corpus_with_sources().texts_for)
        self.assertEqual(attached, [2])
        self.assertTrue(state.startswith("Sources:"))

    def test_nothing_attached(self):
        state, attached = attach_sources("just words", [7], corpus_with_sources().texts_for)
        self.assertEqual((state, attached), ("just words", []))
        self.assertEqual(attach_sources("plain", [], corpus_with_sources().texts_for), ("plain", []))

    def test_state_stays_in_budget(self):
        long_head = "x" * 5000
        state, attached = attach_sources(long_head, [1, 2], corpus_with_sources().texts_for)
        self.assertEqual(len(state) <= evaluate.STATE_CHARS, True)
        # the model's own words are capped at 1500 when sources ride along
        self.assertTrue(state.startswith("x" * 1500 + "\n\nSources:"))
        self.assertEqual(attached, [1, 2])


class ParseSourcesTest(unittest.TestCase):
    """The raw ``sources`` argument normalizes to numbers."""

    def call(self, **arguments):
        return {"name": "evaluate", "arguments": json.dumps(arguments)}

    def test_sources_without_state(self):
        parsed = parse_evaluate_call(self.call(sources=["1", 2.0, "bad", 0, -4], questions={"ok": {"type": "noul"}}))
        self.assertEqual(parsed, ("", {"ok": {"type": "noul"}}, [], [1, 2]))

    def test_nothing_to_judge(self):
        self.assertIsNone(parse_evaluate_call(self.call(questions={"ok": {"type": "noul"}})))
        self.assertIsNone(parse_evaluate_call(self.call(state="words")))


class EvaluateHandlerTest(unittest.TestCase):
    """A real executor over a state whose corpus holds [1] and [2]: the
    decision model is patched to a canned verdict."""

    def test_settlement_carries_refs(self):
        state = Searches(None, [])
        state.corpus = corpus_with_sources()
        call = {
            "name": "evaluate",
            "arguments": json.dumps({"sources": [1, 2], "questions": {"agree": {"type": "noul"}}}),
        }
        verdict = {"answers": {"agree": {"type": "noul", "noul": 0.9}}, "surface": "decision"}
        with mock.patch.object(decision, "evaluate", return_value=verdict) as judge:
            events = list(state.execute([call]))
        judged_state = judge.call_args.args[0]
        self.assertIn("[1] 滑翔形实测", judged_state)
        self.assertIn("[2] 纸张克重", judged_state)
        self.assertIn("Sources:", judged_state)
        settle = next(payload for kind, payload in events if kind == "call")
        self.assertEqual(settle["status"], "ok")
        self.assertEqual(settle["refs"], [1, 2])
        self.assertIn("sources attached by number and judged: [1] [2]", settle["feed"])

    def test_no_refs_no_field(self):
        state = Searches(None, [])
        call = {"name": "evaluate", "arguments": json.dumps({"state": "a b", "questions": {"ok": {"type": "noul"}}})}
        verdict = {"answers": {"ok": {"type": "noul", "noul": 0.1}}, "surface": "decision"}
        with mock.patch.object(decision, "evaluate", return_value=verdict) as judge:
            events = list(state.execute([call]))
        self.assertEqual(judge.call_args.args[0], "a b")
        settle = next(payload for kind, payload in events if kind == "call")
        self.assertNotIn("refs", settle)


if __name__ == "__main__":
    unittest.main()
