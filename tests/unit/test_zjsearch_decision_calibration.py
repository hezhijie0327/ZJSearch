# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Unit tests for calibrated decision ``view`` payloads and non-mutating image handling."""

import copy
import json
import unittest
from unittest import mock

from searx.zjsearch.ai.llm import decision, decision_view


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


if __name__ == "__main__":
    unittest.main()
