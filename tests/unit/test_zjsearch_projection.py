# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run projection's event log at the durable boundary: text deltas
fold but never log, an entry's whole text rides its ``close``, and a
driver death closes the open entries with what they had streamed."""

import unittest
from unittest import mock

from searx.zjsearch.store.pipeline import projection
from searx.zjsearch.store.pipeline import primers as primer_service
from searx.zjsearch.store.pipeline import tags as tag_service
from searx.zjsearch.store.services import settle as settle_service
from searx.zjsearch.store.services import writes as write_service


class RunProjectionLogTest(unittest.TestCase):
    """One projection over mocked store writes: only the event-log batches
    are observed (the knowledge store itself is never touched)."""

    # pylint: disable=protected-access

    def setUp(self):
        self.batches: list[list[dict]] = []
        self.settle_run = mock.Mock()
        patchers = [
            mock.patch.object(
                write_service, "append_events", side_effect=lambda run_id, batch: self.batches.append(list(batch))
            ),
            mock.patch.object(settle_service, "settle_run", self.settle_run),
            mock.patch.object(tag_service, "kick_tag_normalize"),
            mock.patch.object(primer_service, "consolidate_primer"),
            mock.patch.object(write_service, "save_resume"),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.projection = projection.RunProjection("thread", 1, "q", "balanced")

    def logged_kinds(self) -> list[str]:
        self.projection._flush()
        return [str(row["data"].get("e")) for batch in self.batches for row in batch]

    def test_ctx_checkpoint_persists_the_envelope(self):
        """The checkpoint is the resume-by-reference record: the messages
        PLUS the id-space seeds, the subagent registry and the pending
        steers ride one v2 envelope (v1 rows stored the bare array)."""
        self.projection.feed(
            {
                "e": "ctx",
                "round": 3,
                "entry_base": 12,
                "round_base": 3,
                "messages": [{"role": "user", "content": "q"}],
                "subagents": {"S1": {"seq": 1}},
                "steers": ["先看中文来源"],
            },
            9,
        )
        self.projection._flush()
        write_service.save_resume.assert_called_once()
        args, kwargs = write_service.save_resume.call_args
        self.assertEqual(args[0], "thread:1")
        self.assertEqual(args[1], "thread")
        envelope = kwargs["context"]
        self.assertEqual(envelope["v"], 2)
        self.assertEqual(envelope["entry_base"], 12)
        self.assertEqual(envelope["round_base"], 3)
        self.assertEqual(envelope["steers"], ["先看中文来源"])
        self.assertEqual(envelope["messages"], [{"role": "user", "content": "q"}])

    def test_deltas_fold_but_never_log(self):
        for seq, event in enumerate(
            [
                {"e": "open", "id": 1, "kind": "research", "round": 1},
                *[{"e": "think", "id": 1, "t": f"t{number}"} for number in range(50)],
                {"e": "close", "id": 1, "think": "".join(f"t{number}" for number in range(50))},
                {"e": "open", "id": 2, "kind": "write"},
                {"e": "answer", "t": "the "},
                {"e": "answer", "t": "answer"},
                {"e": "close", "id": 2, "answer": "the answer"},
            ],
            start=1,
        ):
            self.projection.feed(event, seq)
        # the run's structure is the log; the text lives on the closes
        self.assertEqual(self.logged_kinds(), ["open", "close", "open", "close"])
        closes = [row["data"] for batch in self.batches for row in batch if row["data"].get("e") == "close"]
        self.assertEqual(len(closes[0]["think"]), 140)
        self.assertEqual(closes[1]["answer"], "the answer")
        # the settle payload still folds the answer from the live deltas
        self.assertEqual("".join(self.projection.answer_parts), "the answer")

    def test_death_closes_open_entries(self):
        for seq, event in enumerate(
            [
                {"e": "open", "id": 1, "kind": "research", "round": 1},
                {"e": "think", "id": 1, "t": "half "},
                {"e": "say", "id": 1, "t": "way"},
                {"e": "open", "id": 2, "kind": "write"},
                {"e": "answer", "t": "partial answer"},
            ],
            start=1,
        ):
            self.projection.feed(event, seq)
        self.projection.finalize()
        kinds = self.logged_kinds()
        self.assertEqual(kinds, ["open", "open", "close", "close", "settle"])
        closes = {
            row["data"]["id"]: row["data"] for batch in self.batches for row in batch if row["data"]["e"] == "close"
        }
        self.assertEqual((closes[1]["think"], closes[1]["say"]), ("half ", "way"))
        self.assertEqual(closes[2]["answer"], "partial answer")
        settle = [row["data"] for batch in self.batches for row in batch if row["data"]["e"] == "settle"][0]
        self.assertEqual(settle["status"], "error")
        self.assertEqual(self.settle_run.call_args.args[0]["answer"], "partial answer")


if __name__ == "__main__":
    unittest.main()
