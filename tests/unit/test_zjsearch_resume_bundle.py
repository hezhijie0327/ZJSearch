# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Resume-by-reference: the store loader that rebuilds a continue
payload from the checkpoint envelope, the thread's sources and the
event log (the outline and the write-phase mark survive a run that
never settled)."""

import unittest
from unittest import mock

from searx.zjsearch.store.services import reads


def canned(rows_by_sql):
    """A db double: matches on a sql substring, answers with rows."""

    class FakeDb:
        current_account = staticmethod(lambda: "anonymous")

        def read_one(self, sql, args):
            for needle, row in rows_by_sql.items():
                if needle in sql:
                    return row
            return None

        def read(self, sql, args):
            for needle, rows in rows_by_sql.items():
                if needle in sql:
                    return rows
            return []

    return FakeDb()


def json_rows(*payloads):
    import json

    return [{"seq": i + 1, "payload_json": json.dumps(payload)} for i, payload in enumerate(payloads)]


class LoadResumeBundleTest(unittest.TestCase):
    def test_full_bundle(self):
        row = {
            "resume_key": "k",
            "context_json": '{"v": 2, "messages": [{"role": "user", "content": "q"}], "entry_base": 12, "round_base": 3, "subagents": {"S1": {"seq": 1}}, "steers": ["先看中文来源"]}',
            "thread_id": "t1",
        }
        with mock.patch.object(
            reads,
            "db",
            canned(
                {
                    "FROM run_resume": row,
                    "FROM run_events": json_rows(
                        {"e": "phase", "name": "write"},
                        {
                            "e": "outline",
                            "title": "报告",
                            "subtitle": "副题",
                            "template": "尽调",
                            "sections": [{"title": "A", "brief": "b", "status": "done"}],
                        },
                        {"e": "open", "id": 13, "entry": 13, "round": 4},
                    ),
                    "FROM items": [
                        {"n": 2, "url": "https://b.example.org/", "title": "B"},
                        {"n": 1, "url": "https://a.example.org/", "title": "A"},
                    ],
                }
            ),
        ):
            bundle = reads.load_resume_bundle("t1:1")
        self.assertEqual(bundle["entry_base"], 13)  # the event log's floor wins over the envelope
        self.assertEqual(bundle["round_base"], 4)
        self.assertTrue(bundle["write_direct"])
        self.assertEqual(bundle["outline"]["title"], "报告")
        self.assertEqual(bundle["outline"]["template"], "尽调")
        self.assertEqual(bundle["outline"]["sections"], [{"title": "A", "brief": "b"}])
        self.assertEqual([source["n"] for source in bundle["sources"]], [2, 1])  # arrival order
        self.assertEqual(bundle["steers"], ["先看中文来源"])
        self.assertEqual(bundle["subagents"], {"S1": {"seq": 1}})

    def test_v1_row_and_no_events(self):
        import json

        row = {"resume_key": None, "context_json": json.dumps([{"role": "user", "content": "q"}]), "thread_id": "t2"}
        with mock.patch.object(reads, "db", canned({"FROM run_resume": row, "FROM run_events": [], "FROM items": []})):
            bundle = reads.load_resume_bundle("t2:2")
        self.assertEqual(bundle["messages"], [{"role": "user", "content": "q"}])
        self.assertEqual((bundle["entry_base"], bundle["round_base"]), (0, 0))
        self.assertFalse(bundle["write_direct"])
        self.assertIsNone(bundle["outline"])

    def test_no_checkpoint(self):
        with mock.patch.object(reads, "db", canned({"FROM run_resume": None})):
            self.assertIsNone(reads.load_resume_bundle("missing:1"))


if __name__ == "__main__":
    unittest.main()
