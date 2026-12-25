# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``set_deliverable`` flip: its ``outline`` event lands AT the flip
(not at the write boundary) and the section titles ride back to the
model in the tool result."""

import json
import unittest
from unittest import mock

from searx.zjsearch.ai.tasks.search import handlers
from searx.zjsearch.ai.tasks.search.executor import Searches

OUTLINE = {
    "title": "折法对比报告",
    "subtitle": "三种折法的实测对比",
    "sections": [
        {
            "id": "s1",
            "title": "折法与纸张",
            "brief": "三种折法的距离与滞空",
            "key_questions": ["哪一种飞得最远"],
            "status": "pending",
        },
        {"id": "s2", "title": "场地安排", "brief": "体育馆的预约方式", "key_questions": [], "status": "pending"},
    ],
}


def flip(shape="report"):
    """One ``set_deliverable`` call through the real executor over a stubbed
    outline completion: ``(state, [(kind, payload), ...])``."""
    state = Searches(None, [])
    call = {"name": "set_deliverable", "arguments": json.dumps({"shape": shape})}
    with mock.patch.object(handlers.report_outline, "build_outline", return_value=OUTLINE):
        return state, list(state.execute([call]))


class SetDeliverableFlipTest(unittest.TestCase):
    """One flip through the real executor over a stubbed outline."""

    def test_outline_lands_at_the_flip(self):
        state, events = flip()
        # the executor's own tail (tool_results, the round's batch) follows
        self.assertEqual([kind for kind, _ in events[:2]], ["outline", "call"])
        outline = events[0][1]
        self.assertEqual((outline["title"], outline["subtitle"]), (OUTLINE["title"], OUTLINE["subtitle"]))
        self.assertEqual([section["status"] for section in outline["sections"]], ["pending", "pending"])
        self.assertNotIn("shape", outline)
        self.assertEqual(state.flip_deliverable, {"outline": OUTLINE, "deck": False})

    def test_deck_flip_carries_shape(self):
        state, events = flip("deck")
        self.assertEqual(events[0][1]["shape"], "deck")
        self.assertTrue(state.flip_deliverable["deck"])

    def test_sections_ride_to_model(self):
        _, events = flip()
        kind, settle = events[1]
        self.assertEqual(kind, "call")
        self.assertEqual(settle["status"], "ok")
        self.assertIn("1. 折法与纸张 -- 三种折法的距离与滞空", settle["feed"])
        self.assertIn("2. 场地安排 -- 体育馆的预约方式", settle["feed"])

    def test_bad_shape_is_refused(self):
        state = Searches(None, [])
        call = {"name": "set_deliverable", "arguments": json.dumps({"shape": "essay"})}
        events = list(state.execute([call]))
        self.assertEqual(events[0][0], "call")
        self.assertEqual(events[0][1]["status"], "error")
        self.assertNotIn("outline", [kind for kind, _ in events])
        self.assertIsNone(state.flip_deliverable)


if __name__ == "__main__":
    unittest.main()
