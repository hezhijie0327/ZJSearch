# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The engine fan-out draws on ONE process-wide admission: the lead's
pool and every subagent's pool share it."""

import unittest
from unittest import mock

from searx.zjsearch.ai.tasks.search import gather
from searx.zjsearch.ai.tasks.search.executor import Searches


def lane():
    state = Searches(None, [])
    state.prefs = None
    state.search_language = ""
    state.user_plugins = []
    return state


class AdmissionTest(unittest.TestCase):
    """The search holds one admission slot for its engine round and
    releases it when the round ends."""

    def test_slot_held_and_released(self):
        sem = gather._SEARCH_ADMISSION
        taken = gather.SEARCH_ADMISSION_SLOTS - 1
        for _ in range(taken):
            sem.acquire()
        inside = []
        fake_search = mock.Mock(search=mock.Mock(side_effect=lambda: inside.append(sem.acquire(blocking=False))))
        try:
            with (
                mock.patch.object(
                    gather, "get_search_query_from_webapp", return_value=("query", None, None, None, None)
                ),
                mock.patch.object(gather, "SearchWithPlugins", return_value=fake_search),
            ):
                lane()._search_one("folds", "general", "", [], [])
            # every slot was taken while the search ran ...
            self.assertEqual(inside, [False])
            # ... and exactly the search's own slot is free again
            self.assertTrue(sem.acquire(blocking=False))
            self.assertFalse(sem.acquire(blocking=False))
            sem.release()
        finally:
            for _ in range(taken):
                sem.release()


if __name__ == "__main__":
    unittest.main()
