# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Unit tests for ControlBox steer retraction (chip dismiss really withdraws
the message from the guide lane / preempt slot, and keeps reorder's multiset
consistent with the live queue)."""

import unittest

from searx.zjsearch.ai.runtime.host import ControlBox


class ControlBoxRetractTest(unittest.TestCase):
    def test_retract_removes_queued_steer_so_it_never_drains(self):
        box = ControlBox()
        self.assertTrue(box.steer("focus on price", preempt=False))
        self.assertTrue(box.steer("also check warranty", preempt=False))
        self.assertTrue(box.retract("focus on price"))
        self.assertEqual(box.snapshot()["steers"], ["also check warranty"])
        drained = box.poll_steer()
        self.assertEqual(drained[0], "also check warranty")
        self.assertEqual(box.poll_steer(), ("", None))

    def test_retract_removes_only_one_duplicate_occurrence(self):
        box = ControlBox()
        box.steer("repeat", preempt=False)
        box.steer("repeat", preempt=False)
        self.assertTrue(box.retract("repeat"))
        self.assertEqual(box.snapshot()["steers"], ["repeat"])

    def test_retract_clears_matching_preempt_slot(self):
        box = ControlBox()
        box.steer("urgent pivot", preempt=True)
        self.assertTrue(box.retract("urgent pivot"))
        self.assertIsNone(box.interrupt())

    def test_retract_already_drained_returns_false_and_reorder_matches_after_retract(self):
        box = ControlBox()
        box.steer("first", preempt=False)
        box.steer("second", preempt=False)
        box.steer("third", preempt=False)
        self.assertTrue(box.retract("second"))
        self.assertTrue(box.reorder(["third", "first"]))
        first, _ = box.poll_steer()
        self.assertEqual(first, "third")
        self.assertFalse(box.retract("third"))


if __name__ == "__main__":
    unittest.main()
