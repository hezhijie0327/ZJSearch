# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The boot-time auto-resume's mechanics: the eligibility query, the
continue payload's shape and the schedule write-back's guard."""

import unittest
from unittest import mock

from searx.zjsearch.ai.runtime import auto_resume


def canned(reads=None, read_one=None):
    class FakeDb:
        current_account = staticmethod(lambda: "anonymous")

        def read(self, _sql, _args):
            return reads or []

        def read_one(self, _sql, _args):
            return read_one

    return FakeDb()


class CandidatesTest(unittest.TestCase):
    """The eligibility filter: streaming + checkpoint + attempts + age."""

    def test_query_binds_the_guards(self):
        captured = {}

        def read(sql, args):
            captured["sql"] = sql
            captured["args"] = args
            return [
                {
                    "account_id": "anonymous",
                    "run_id": "t:1",
                    "thread_id": "t",
                    "q": "q",
                    "mode": "balanced",
                    "run_no": 1,
                }
            ]

        with mock.patch.object(
            auto_resume,
            "db",
            (
                canned(reads=None)
                if False
                else type("D", (), {"read": staticmethod(read), "current_account": staticmethod(lambda: "anonymous")})
            ),
        ):
            found = auto_resume.candidates(max_age_ms=1000)
        self.assertEqual(len(found), 1)
        self.assertIn("resume_attempts < ?", captured["sql"])
        self.assertIn("r.status = 'streaming'", captured["sql"])
        self.assertEqual(captured["args"][0], auto_resume.MAX_ATTEMPTS)
        # the age bound rides as now - max_age_ms
        self.assertLess(captured["args"][1], __import__("time").time() * 1000)
        self.assertEqual(captured["args"][2], auto_resume.MAX_RUNS_PER_BOOT)


class BuildPayloadTest(unittest.TestCase):
    """The continue body: the run's own slot and shape + the reference."""

    def test_balanced(self):
        payload = auto_resume.build_payload(
            {"q": "q", "thread_id": "t", "run_no": 2, "mode": "balanced", "run_id": "t:2"}
        )
        self.assertEqual(payload["run_no"], 2)  # the same run slot: the timeline continues
        self.assertEqual(payload["mode"], "balanced")
        self.assertEqual(payload["resume_from"], "t:2")
        self.assertEqual(payload["clarify_state"], "answered")

    def test_report_and_deck_map_to_deep(self):
        report = auto_resume.build_payload({"q": "q", "thread_id": "t", "run_no": 1, "mode": "report", "run_id": "t:1"})
        self.assertEqual((report["mode"], report["report"], report.get("deck")), ("deep", True, None))
        deck = auto_resume.build_payload({"q": "q", "thread_id": "t", "run_no": 1, "mode": "deck", "run_id": "t:1"})
        self.assertEqual((deck["mode"], deck["deck"], deck.get("report")), ("deep", True, None))


class GateTest(unittest.TestCase):
    """The feature gate: no store or the block off -- no resume."""

    def test_disabled_without_the_store(self):
        with (
            mock.patch.object(auto_resume.store_config, "configured", return_value=False),
            mock.patch.object(auto_resume.ai_config, "zj_block", return_value={"auto_resume": True}),
        ):
            self.assertFalse(auto_resume.auto_resume_enabled())

    def test_disabled_by_the_block(self):
        with (
            mock.patch.object(auto_resume.store_config, "configured", return_value=True),
            mock.patch.object(auto_resume.ai_config, "zj_block", return_value={"auto_resume": False}),
        ):
            self.assertFalse(auto_resume.auto_resume_enabled())

    def test_enabled_by_default(self):
        with (
            mock.patch.object(auto_resume.store_config, "configured", return_value=True),
            mock.patch.object(auto_resume.ai_config, "zj_block", return_value={}),
        ):
            self.assertTrue(auto_resume.auto_resume_enabled())


class MarkSettledTest(unittest.TestCase):
    """The schedule write-back touches RUNNING rows only."""

    def test_update_guards_the_status(self):
        executed = []

        class FakeTx:
            def execute(self, sql, args):
                executed.append((sql, args))

        class FakeDb:
            current_account = staticmethod(lambda: "anonymous")

            @staticmethod
            def write_tx():
                return _Ctx()

        class _Ctx:
            def __enter__(self):
                return FakeTx()

            def __exit__(self, *args):
                return False

        from searx.zjsearch.schedule import worker

        with mock.patch.object(worker, "db", FakeDb()):
            worker.mark_thread_settled("anonymous", "t1", "done")
        sql, args = executed[0]
        self.assertIn("status = 'running'", sql)
        self.assertEqual(args[0], "done")
        self.assertEqual(args[3], "t1")


if __name__ == "__main__":
    unittest.main()
