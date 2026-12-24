# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Unit tests for calibrated decision ``view`` payloads and non-mutating image handling."""

import copy
import json
import unittest
from types import SimpleNamespace
from unittest import mock

from searx.zjsearch.ai.core import wire_format
from searx.zjsearch.ai.llm import decision, decision_view
from searx.zjsearch.ai.tasks.search import entity_gate, referee


class DecisionViewHelperTest(unittest.TestCase):
    def test_stable_decision_id_deterministic_and_unique(self):
        first = decision_view.stable_decision_id("coverage", {"b": 2, "a": [1, 2]})
        same_reordered = decision_view.stable_decision_id("coverage", {"a": [1, 2], "b": 2})
        second = decision_view.stable_decision_id("coverage", {"a": [1, 3], "b": 2})
        other_purpose = decision_view.stable_decision_id("plan_review", {"a": [1, 2], "b": 2})
        self.assertEqual(first, same_reordered)
        self.assertNotEqual(first, second)
        self.assertNotEqual(first, other_purpose)
        self.assertTrue(first.startswith("dec_"))
        json.dumps(first)

    def test_build_decision_view_filters_none_keeps_zero_and_optional_fields(self):
        item = {"key": "k1", "kind": "noul", "value": 0.0, "threshold": None, "status": "pass"}
        plain = decision_view.build_decision_view([item])
        self.assertEqual(
            plain, {"version": 1, "items": [{"key": "k1", "kind": "noul", "value": 0.0, "status": "pass"}]}
        )
        full = decision_view.build_decision_view([item], threshold=0.45, outcome="done")
        self.assertEqual(full["threshold"], 0.45)
        self.assertEqual(full["outcome"], "done")

    def test_noul_view_item_pass_warn_fail_pending_semantics(self):
        threshold = 0.45
        passing = decision_view.noul_view_item(
            "s_1",
            "Source One",
            value=0.9,
            threshold=threshold,
            polarity="for",
            status="pass" if 0.9 >= threshold else "fail",
            ref=1,
        )
        failing = decision_view.noul_view_item(
            "s_2",
            "Source Two",
            value=0.2,
            threshold=threshold,
            polarity="for",
            status="pass" if 0.2 >= threshold else "fail",
            ref=2,
        )
        pending = decision_view.noul_view_item(
            "s_3",
            "Source Three",
            value=None,
            threshold=threshold,
            polarity="for",
            status="pending",
            ref=3,
        )
        self.assertEqual(passing["status"], "pass")
        self.assertEqual(failing["status"], "fail")
        self.assertEqual(failing["ref"], 2)
        self.assertEqual(pending["status"], "pending")
        self.assertNotIn("value", pending)
        self.assertEqual(pending["threshold"], 0.45)
        self.assertEqual(pending["ref"], 3)

    def test_noul_view_item_sources_and_omitted_threshold(self):
        item = decision_view.noul_view_item(
            "f_4",
            "Finding #4",
            value=0.7,
            polarity="against",
            status="warn",
            sources=[3, 1, 3, "2", "bad", None, True, 0],
            subject="Claim text",
        )
        self.assertEqual(item["sources"], [3, 1, 2])
        self.assertEqual(item["polarity"], "against")
        self.assertEqual(item["subject"], "Claim text")
        self.assertNotIn("threshold", item)
        empty_sources = decision_view.noul_view_item("f_5", "Finding #5", sources=[])
        self.assertNotIn("sources", empty_sources)

    def test_choice_and_score_view_items(self):
        choice = decision_view.choice_view_item(
            "task_0",
            "Cytiva",
            "uncovered",
            probabilities={"covered": 0.0, "uncovered": 1.0},
            polarity="for",
            status="warn",
            note="Needs own research",
        )
        self.assertEqual(choice["kind"], "choice")
        self.assertEqual(choice["chosen"], "uncovered")
        self.assertNotIn("threshold", choice)
        self.assertEqual(choice["probabilities"], {"covered": 0.0, "uncovered": 1.0})

        score = decision_view.score_view_item(
            "depth",
            "Depth instruction",
            value=2,
            scale_max=4,
            legend={"0": "low", "1": "mid", "2": "deep", "3": "high", "4": "max"},
        )
        self.assertEqual(score["value"], 2)
        self.assertEqual(score["scale_max"], 4)
        self.assertNotIn("threshold", score)
        self.assertNotIn("polarity", score)
        self.assertNotIn("status", score)

    def test_score_scale_max(self):
        self.assertEqual(
            decision_view.score_scale_max({"legend": {"0": "a", "4": "b"}, "probabilities": {"0": 0.1}}), 4
        )
        self.assertEqual(decision_view.score_scale_max({"probabilities": {"0": 0.2, "3": 0.8}}), 3)
        self.assertEqual(decision_view.score_scale_max({}, {"criteria": ["a", "b", "c"]}), 2)
        self.assertIsNone(decision_view.score_scale_max({}, {}))

    def test_evaluate_view_items_preserves_real_fields_without_gate_status(self):
        answers = {
            "rel": {"type": "noul", "noul": 0.72, "confidence": 0.8},
            "kind": {"type": "choice", "choice": "a", "probabilities": {"a": 0.8, "b": 0.2}, "confidence": 0.5},
            "lvl": {
                "type": "score",
                "score": 3,
                "confidence": 0.6,
                "legend": {"0": "L0", "1": "L1", "2": "L2", "3": "L3", "4": "L4"},
                "probabilities": {"0": 0.05, "1": 0.05, "2": 0.1, "3": 0.6, "4": 0.2},
            },
        }
        record_questions = [{"name": "rel", "instructions": "Is it relevant?"}]
        items = decision_view.evaluate_view_items(answers, record_questions)
        by_key = {item["key"]: item for item in items}
        self.assertEqual(by_key["rel"]["label_text"], "Is it relevant?")
        self.assertEqual(by_key["rel"]["value"], 0.72)
        self.assertEqual(by_key["lvl"]["value"], 3)
        self.assertEqual(by_key["lvl"]["scale_max"], 4)
        self.assertEqual(by_key["lvl"]["legend"]["3"], "L3")
        self.assertEqual(by_key["kind"]["chosen"], "a")
        for item in items:
            self.assertNotIn("threshold", item)
            self.assertNotIn("status", item)
            self.assertNotIn("polarity", item)

        chat_items = decision_view.evaluate_view_items(answers, record_questions, include_confidence=False)
        for item in chat_items:
            self.assertNotIn("confidence", item)


class EvaluateNonMutationTest(unittest.TestCase):
    def test_evaluate_does_not_mutate_caller_questions_images(self):
        questions = {
            "q1": {
                "type": "noul",
                "instructions": "Does the image match?",
                "images": ["https://example.com/per-q.png"],
            },
            "q2": {
                "type": "choice",
                "instructions": "Pick one",
                "criteria": {"a": "A", "b": "B"},
            },
        }
        snapshot = copy.deepcopy(questions)
        received: dict = {}

        def fake_resolve(urls, start=1, profile="typesafe"):
            return [
                {"ref": f"image-{i}", "data_base64": "QUJD", "format": "png"}
                for i, _url in enumerate(urls or [], start)
            ]

        fake_surface = mock.Mock()
        fake_surface.decide.side_effect = lambda **kwargs: (
            received.update(kwargs) or {"answers": {"q1": {"type": "noul", "noul": 0.9}}, "usage": {}}
        )
        with (
            mock.patch.object(decision, "enabled", return_value=True),
            mock.patch.object(decision, "configured", return_value=True),
            mock.patch.object(decision, "sdk", return_value="typesafe"),
            mock.patch.object(decision.importlib.util, "find_spec", return_value=object()),
            mock.patch.object(decision, "resolve_images", side_effect=fake_resolve),
            mock.patch.object(decision, "_surface", return_value=fake_surface),
        ):
            out = decision.evaluate(
                "state text",
                questions,
                images=["https://example.com/shared.png"],
            )

        self.assertIsNotNone(out)
        self.assertEqual(questions, snapshot)
        self.assertIn("images", questions["q1"])
        self.assertNotIn("image_refs", questions["q1"])
        sent_questions = received["questions"]
        self.assertNotIn("images", sent_questions["q1"])
        self.assertEqual(sent_questions["q1"]["image_refs"], ["image-2"])
        self.assertEqual([img["ref"] for img in received["images"]], ["image-1", "image-2"])

    def test_evaluate_dropped_images_still_leave_caller_untouched(self):
        questions = {"q1": {"type": "noul", "instructions": "Judge", "images": ["https://example.com/missing.png"]}}
        snapshot = copy.deepcopy(questions)
        fake_surface = mock.Mock()
        fake_surface.decide.return_value = {"answers": {"q1": {"type": "noul", "noul": 0.5}}, "usage": {}}
        with (
            mock.patch.object(decision, "enabled", return_value=True),
            mock.patch.object(decision, "configured", return_value=True),
            mock.patch.object(decision, "sdk", return_value="typesafe"),
            mock.patch.object(decision.importlib.util, "find_spec", return_value=object()),
            mock.patch.object(decision, "resolve_images", return_value=[]),
            mock.patch.object(decision, "_surface", return_value=fake_surface),
        ):
            out = decision.evaluate("state", questions)
        self.assertIsNotNone(out)
        self.assertEqual(questions, snapshot)
        self.assertNotIn("image_refs", fake_surface.decide.call_args.kwargs["questions"]["q1"])


class ProducerCalibrationTest(unittest.TestCase):
    def test_coverage_referee_emits_calibrated_view_and_keeps_legacy_fields(self):
        state = SimpleNamespace(
            coverage=SimpleNamespace(
                task_list=[{"title": "Alpha facet", "status": "open"}, {"title": "Beta facet", "status": "open"}]
            ),
            round_new_titles=["New title"],
            _referee_signature=None,
            judgments=[],
            account=None,
            round_no=3,
        )
        state._referee_questions = lambda tasks: referee.RefereeMixin._referee_questions(state, tasks)
        state._append_note = lambda feeds, note: feeds.append(note)
        answers = {"task_0": {"type": "noul", "noul": 0.85}, "task_1": {"type": "noul", "noul": 0.3}}
        with (
            mock.patch.object(referee.decision, "available", return_value=True),
            mock.patch.object(referee, "decision_features", return_value={"enabled": True, "done_min": 0.6}),
            mock.patch.object(referee.decision, "evaluate", return_value={"answers": answers}),
        ):
            referee.RefereeMixin._coverage_referee(state, [])
            referee.RefereeMixin._coverage_referee(state, [])
        # second call with identical signature is deduplicated, as before
        self.assertEqual(len(state.judgments), 1)
        entry = state.judgments[0]
        self.assertEqual(entry["purpose"], "coverage")
        self.assertEqual(entry["answers"], answers)
        self.assertEqual(entry["target"], "Alpha facet / Beta facet")
        self.assertEqual(entry["view"]["threshold"], 0.6)
        items = entry["view"]["items"]
        self.assertEqual([i["label_text"] for i in items], ["Alpha facet", "Beta facet"])
        self.assertEqual([i["status"] for i in items], ["pass", "fail"])
        self.assertEqual([i["polarity"] for i in items], ["for", "for"])
        self.assertEqual([i["threshold"] for i in items], [0.6, 0.6])
        self.assertEqual(
            entry["id"],
            decision_view.stable_decision_id(
                "coverage",
                {"round": 3, "target": "Alpha facet / Beta facet", "answers": answers},
            ),
        )
        line = wire_format.encode({"e": "decisions", "round": 3, "items": [entry]})
        self.assertTrue(line.endswith("\n"))
        self.assertEqual(json.loads(line)["items"][0]["view"], entry["view"])

    def test_plan_review_emits_record_questions_and_calibrated_view(self):
        class FakeSelf:
            deliverable_entities = ["Entity X"]
            account = None
            round_no = 1

            def __init__(self):
                self.judgments = []

            _plan_review = referee.RefereeMixin._plan_review

        fake = FakeSelf()
        answers = {
            "task_0": {"type": "noul", "noul": 0.9},
            "task_1": {"type": "noul", "noul": 0.2},
            "plan_complete": {"type": "noul", "noul": 0.3},
        }
        with (
            mock.patch.object(referee.decision, "available", return_value=True),
            mock.patch.object(referee, "decision_features", return_value={"enabled": True, "max_tasks": 4}),
            mock.patch.object(referee.decision, "evaluate", return_value={"answers": answers}),
        ):
            fake._plan_review([{"title": "Task one"}, {"title": "Task two"}])
        entry = fake.judgments[0]
        self.assertEqual(entry["weak"], 1)
        self.assertEqual(entry["tasks"], 2)
        self.assertEqual(entry["answers"], answers)
        self.assertNotIn("covered by this round's sources", entry["question"])
        self.assertEqual({q["name"] for q in entry["record_questions"]}, {"task_0", "task_1", "plan_complete"})
        items = entry["view"]["items"]
        self.assertEqual([i["status"] for i in items], ["pass", "warn", "fail"])
        self.assertEqual(items[0]["label_text"], "Task one")
        self.assertTrue(all(i["threshold"] == 0.5 for i in items))

    def test_evidence_and_claim_check_mark_unjudged_pending_without_faking_scores(self):
        class FakeCorpus:
            def __init__(self, lines):
                self._lines = lines

            def __len__(self):
                return len(self._lines)

            def pack(self, _text, k=4, budget=2000):
                return self._lines

        class FakeSelf:
            account = None
            round_no = 2
            question_held = "What is the span?"
            head_sources = {1: {"title": "Source One", "snippet": "one"}, 2: {"title": "Source Two", "snippet": "two"}}
            entries = {1: {"title": "Source One"}, 2: {"title": "Source Two"}}
            facts = [{"id": 7, "text": "The span is 1000 m long", "status": "active", "refs": [1, "2"]}]
            corpus = FakeCorpus(["independent evidence about other measures"])
            round_new_titles = []

            def __init__(self):
                self.judgments = []
                self.feed = []
                self.feed_chars = 0
                self.facts = copy.deepcopy(type(self).facts)

            evidence_check = referee.RefereeMixin.evidence_check

        def fake_evaluate(_state, questions, **_kwargs):
            if "reliable_evidence" in questions:
                if "Source One" in str(_state.get("source")):
                    return {"answers": {"reliable_evidence": {"type": "noul", "noul": 0.8}}}
                raise RuntimeError("decision timeout")
            return {"answers": {"contradicted": {"type": "noul", "noul": 0.75}}}

        fake = FakeSelf()
        features = {
            "evidence_check": {"enabled": True, "head": 8, "pass_min": 0.45},
            "claim_check": {"enabled": True, "max_facts": 6, "contradict_min": 0.55},
        }
        with (
            mock.patch.object(referee.decision, "available", return_value=True),
            mock.patch.object(referee, "decision_features", side_effect=lambda key: features[key]),
            mock.patch.object(referee.decision, "evaluate", side_effect=fake_evaluate),
        ):
            events = fake.evidence_check()

        self.assertEqual(len(events), 2)
        src_entry = fake.judgments[0]
        self.assertEqual(src_entry["purpose"], "evidence")
        self.assertEqual(src_entry["failing"], [])
        self.assertEqual(src_entry["answers"]["s_2"], {"type": "noul", "noul": 1.0})
        src_items = {i["key"]: i for i in src_entry["view"]["items"]}
        self.assertEqual(src_items["s_1"]["status"], "pass")
        self.assertEqual(src_items["s_1"]["ref"], 1)
        self.assertEqual(src_items["s_1"]["label_text"], "Source One")
        self.assertEqual(src_items["s_1"]["value"], 0.8)
        self.assertEqual(src_items["s_2"]["status"], "pending")
        self.assertNotIn("value", src_items["s_2"])
        self.assertEqual(src_items["s_2"]["ref"], 2)
        self.assertEqual(src_items["s_2"]["threshold"], 0.45)

        claim_entry = fake.judgments[1]
        self.assertEqual(claim_entry["purpose"], "claim_check")
        self.assertEqual(claim_entry["failing"], [7])
        claim_item = claim_entry["view"]["items"][0]
        self.assertEqual(claim_item["status"], "warn")
        self.assertEqual(claim_item["polarity"], "against")
        self.assertEqual(claim_item["threshold"], 0.55)
        self.assertEqual(claim_item["sources"], [1, 2])
        self.assertEqual(claim_item["subject"], "The span is 1000 m long")
        self.assertEqual(claim_item["value"], 0.75)
        self.assertTrue(fake.facts[0]["contested"])

        for event in events:
            decoded = json.loads(wire_format.encode(event))
            self.assertEqual(decoded["e"], "decisions")

        # claim gate with no retrieved evidence (pack returns nothing outside the
        # finding itself) is unjudged: pending, omitted value, not contested
        class PacklessCorpus(FakeCorpus):
            def __len__(self):
                return 5

            def pack(self, _text, k=4, budget=2000):
                return []

        class NoEvidenceSelf(FakeSelf):
            corpus = PacklessCorpus([])

        quiet = NoEvidenceSelf()
        features["evidence_check"] = {"enabled": False}
        with (
            mock.patch.object(referee.decision, "available", return_value=True),
            mock.patch.object(referee, "decision_features", side_effect=lambda key: features[key]),
            mock.patch.object(referee.decision, "evaluate", side_effect=fake_evaluate),
        ):
            quiet.evidence_check()
        quiet_claim = quiet.judgments[0]
        quiet_item = quiet_claim["view"]["items"][0]
        self.assertEqual(quiet_item["status"], "pending")
        self.assertNotIn("value", quiet_item)
        self.assertEqual(quiet_claim["failing"], [])
        self.assertNotIn("contested", quiet.facts[0])

    def test_entity_gate_view_uses_clean_name_and_note(self):
        state = SimpleNamespace(
            entity_gate_done=False,
            question_held="Recommend for Cytiva",
            cfg={},
            attached_files=[],
            account=None,
            judgments=[],
            deliverable_entities=[],
        )
        extracted = [{"name": "Cytiva", "why": "Counterparty"}, {"name": "BetaCorp", "why": "Competitor to profile"}]
        with (
            mock.patch.object(entity_gate, "_extract", return_value=extracted),
            mock.patch.object(entity_gate, "_uncovered", return_value=["BetaCorp"]),
        ):
            note = entity_gate.run_once(state, [{"title": "Cytiva overview"}])
        self.assertIsNotNone(note)
        entry = state.judgments[0]
        self.assertEqual(entry["record_questions"][0]["instructions"], "Cytiva -- Counterparty")
        items = entry["view"]["items"]
        self.assertEqual([i["label_text"] for i in items], ["Cytiva", "BetaCorp"])
        self.assertEqual([i["note"] for i in items], ["Counterparty", "Competitor to profile"])
        self.assertEqual([i["chosen"] for i in items], ["covered", "uncovered"])
        self.assertEqual([i["status"] for i in items], ["pass", "warn"])
        for item in items:
            self.assertNotIn("threshold", item)
        self.assertEqual(entry["answer"]["task_1"]["choice"], "uncovered")


if __name__ == "__main__":
    unittest.main()
