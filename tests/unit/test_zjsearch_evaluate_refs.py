# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``evaluate`` tool's by-reference lane: gathered sources named by
[n] join the judged state (the model pastes no evidence), and the
settlement carries the numbers it judged."""

import json
import threading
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



class ParseDetailedTest(unittest.TestCase):
    """Precise parse errors and type aliases (never a fake model-unavailable)."""

    def call(self, **arguments):
        return {"name": "evaluate", "arguments": json.dumps(arguments)}

    def test_type_aliases_normalize(self):
        from searx.zjsearch.ai.tools import parse_evaluate_detailed

        parsed, problems = parse_evaluate_detailed(
            self.call(state="claim x", questions=[{"name": "ok", "type": "boolean"}, {"name": "yes", "type": "yes/no"}])
        )
        self.assertIsNotNone(parsed)
        self.assertEqual(problems, [])
        self.assertEqual(parsed[1]["ok"]["type"], "noul")
        self.assertEqual(parsed[1]["yes"]["type"], "noul")

    def test_choice_without_criteria_names_the_field(self):
        from searx.zjsearch.ai.tools import parse_evaluate_detailed

        parsed, problems = parse_evaluate_detailed(
            self.call(state="a vs b", questions=[{"name": "best", "type": "choice", "instructions": "pick"}])
        )
        self.assertIsNone(parsed)
        self.assertTrue(any("criteria" in msg and "best" in msg for msg in problems))

    def test_partial_invalid_keeps_valid_questions(self):
        from searx.zjsearch.ai.tools import parse_evaluate_detailed

        parsed, problems = parse_evaluate_detailed(
            self.call(
                sources=[1],
                questions=[
                    {"name": "bad", "type": "score", "instructions": "grade"},
                    {"name": "ok", "type": "noul", "instructions": "supported?"},
                ],
            )
        )
        self.assertIsNotNone(parsed)
        self.assertEqual(list(parsed[1]), ["ok"])
        self.assertTrue(any('"bad"' in msg and "legend array" in msg for msg in problems))


class PooledEvaluateAndWriterFeedTest(unittest.TestCase):
    """The pooled execution, the writer feed handoff, and honest verdict text."""

    def call(self, **arguments):
        return {"name": "evaluate", "arguments": json.dumps(arguments)}

    def test_evaluate_runs_off_the_driver_thread_and_feeds_writer(self):
        state = Searches(None, [])
        state.corpus = corpus_with_sources()
        seen = {}

        def fake_eval(*_args, **_kwargs):
            seen["thread"] = threading.get_ident()
            return {"answers": {"supported": {"type": "noul", "noul": 0.92}}, "surface": "decision"}

        driver_thread = threading.get_ident()
        with mock.patch.object(decision, "evaluate", side_effect=fake_eval):
            events = list(
                state.execute(
                    [
                        self.call(
                            sources=[1],
                            questions=[
                                {
                                    "name": "supported",
                                    "type": "noul",
                                    "instructions": "Does [1] say fold one holds six seconds?",
                                }
                            ],
                        )
                    ]
                )
            )
        self.assertIn("thread", seen)
        self.assertNotEqual(seen["thread"], driver_thread)
        settle = next(payload for kind, payload in events if kind == "call")
        self.assertEqual(settle["status"], "ok")
        # the WRITER feed carries the verdict summary and its source refs
        writer_block = next((block for block in state.feed if "Decision check" in block), "")
        self.assertTrue(writer_block, f"no Decision check block in writer feed: {state.feed}")
        self.assertIn("Does [1] say fold one holds six seconds?", writer_block)
        self.assertIn("yes 92%", writer_block)
        self.assertIn("[1]", writer_block)

    def test_choice_missing_criteria_error_never_blames_the_model(self):
        state = Searches(None, [])
        with mock.patch.object(decision, "evaluate") as judge:
            events = list(
                state.execute(
                    [self.call(state="a vs b", questions=[{"name": "best", "type": "choice", "instructions": "pick"}])]
                )
            )
        judge.assert_not_called()
        settle = next(payload for kind, payload in events if kind == "call")
        self.assertEqual(settle["status"], "error")
        self.assertIn("criteria", settle["feed"])
        self.assertNotIn("unavailable", settle["feed"])

    def test_refusal_never_becomes_hundred_percent_no(self):
        state = Searches(None, [])
        verdict = {"answers": {"ok": {"type": "refusal"}}, "surface": "decision"}
        with mock.patch.object(decision, "evaluate", return_value=verdict):
            events = list(state.execute([self.call(state="x", questions={"ok": {"type": "noul"}})]))
        settle = next(payload for kind, payload in events if kind == "call")
        self.assertNotIn("no 100%", settle["feed"])
        self.assertIn("refusal", settle["feed"])
        for block in state.feed:
            self.assertNotIn("no 100%", block)

    def test_chat_fallback_hides_the_hardcoded_half_confidence(self):
        state = Searches(None, [])
        verdict = {"answers": {"pick": {"type": "choice", "choice": "A", "confidence": 0.5}}, "surface": "chat"}
        with mock.patch.object(decision, "evaluate", return_value=verdict):
            events = list(
                state.execute(
                    [self.call(state="A or B", questions={"pick": {"type": "choice", "criteria": {"A": "1", "B": "2"}}})]
                )
            )
        settle = next(payload for kind, payload in events if kind == "call")
        self.assertIn("A", settle["feed"])
        self.assertNotIn("0.5", settle["feed"])
        writer_block = next((block for block in state.feed if "Decision check" in block), "")
        self.assertIn("A", writer_block)
        self.assertNotIn("0.5", writer_block)

    def test_calculate_lands_in_writer_feed(self):
        state = Searches(None, [])
        list(state.execute([{"name": "calculate", "arguments": json.dumps({"expression": "35 * 1.08"})}]))
        self.assertTrue(any("Calculation:" in block and "= 37.8" in block for block in state.feed), state.feed)


class FetchTextDocumentTest(unittest.TestCase):
    """fetch accepts txt/md text documents and teaches open+read for web pages."""

    def test_text_document_urls_convert(self):
        from searx.zjsearch.ai.tools.browse import read as reader

        with (
            mock.patch.object(reader, "configured", return_value=True),
            mock.patch.object(reader, "guard_url", side_effect=lambda u: u),
            mock.patch.object(reader, "_fetch_document", return_value=b"plain body") as fetcher,
        ):
            title, text = reader.read_document("https://example.com/llms.txt")
        self.assertEqual(text, "plain body")
        self.assertIn("llms.txt", title)
        self.assertEqual(fetcher.call_args.args[1], "txt")

    def test_fetch_non_document_error_names_fetch_not_read(self):
        from searx.zjsearch.ai.tools.browse import read as reader

        with (
            mock.patch.object(reader, "configured", return_value=True),
            mock.patch.object(reader, "guard_url", side_effect=lambda u: u),
        ):
            with self.assertRaises(reader.PageReadError) as ctx:
                reader.read_document("https://example.com/page")
        msg = str(ctx.exception)
        self.assertIn("fetch(url)", msg)
        self.assertIn("open(url)", msg)
        self.assertNotIn("read(url) is", msg)


class EvaluatePerQuestionJudgmentsTest(unittest.TestCase):
    """One evaluate pass with N answered questions lands as N separate
    judgment records (rail count = verdict count, unique ids, single-question
    titles), and the compact meta never mislabels yes probability as no."""

    def call(self, **arguments):
        return {"name": "evaluate", "arguments": json.dumps(arguments)}

    def test_three_noul_questions_produce_three_judgment_records(self):
        state = Searches(None, [])
        verdict = {
            "answers": {
                "shape": {"type": "noul", "noul": 0.99},
                "regional": {"type": "noul", "noul": 0.01},
                "origin": {"type": "noul", "noul": 1.0},
            },
            "surface": "decision",
        }
        q_list = [
            {"name": "shape", "type": "noul", "instructions": "Do sources [1] and [3] agree on shape?"},
            {"name": "regional", "type": "noul", "instructions": "Does [16] support the regional divide?"},
            {"name": "origin", "type": "noul", "instructions": "Do [16] and [1] agree on common origin?"},
        ]
        with mock.patch.object(decision, "evaluate", return_value=verdict):
            events = list(state.execute([self.call(state="passage", questions=q_list)]))
        self.assertEqual(len(state.judgments), 3)
        ids = {j["id"] for j in state.judgments}
        self.assertEqual(len(ids), 3, f"judgment ids must be distinct: {ids}")
        titles = {j["question"] for j in state.judgments}
        self.assertEqual(len(titles), 3)
        for j in state.judgments:
            self.assertEqual(len(j["answers"]), 1)
            self.assertNotIn(" / Does ", j["question"])

        dec_events = [payload for kind, payload in events if kind == "decisions"]
        self.assertEqual(len(dec_events), 1)
        self.assertEqual(len(dec_events[0]["items"]), 3)

    def test_judge_result_uses_winning_side_probability(self):
        out = {"answers": {"a": {"type": "noul", "noul": 0.99}, "b": {"type": "noul", "noul": 0.01}}, "surface": "decision"}
        text = state_method_judge_result(out, "zh-CN")
        self.assertIn("yes 99%", text)
        self.assertIn("no 99%", text)
        self.assertNotIn("no 1%", text)


def state_method_judge_result(out, lang):
    from searx.zjsearch.ai.tasks.search.handlers import DispatchMixin

    return DispatchMixin._judge_result(out, lang)


if __name__ == "__main__":
    unittest.main()
