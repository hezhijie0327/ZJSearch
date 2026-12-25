# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run journal's unit tests: the writer thread's batched append (seq
order, per-key isolation, the row cap), the flush contract, the sweep on
the writer thread and the ``created`` index."""

import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from searx.zjsearch.ai.runtime import journal as run_journal


class RunJournalTest(unittest.TestCase):
    """One journal over a temporary file: the module's temp-dir path is
    patched for the test, so the developer's real shadow is never touched."""

    # the writer's seams are the journal's private machinery -- gated here
    # pylint: disable=protected-access

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.object(run_journal, "_db_path", lambda gen: os.path.join(tmp.name, f"journal{gen}.db"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.journal = run_journal.RunJournal()
        self.addCleanup(self.journal.close)

    @staticmethod
    def line(seq: int) -> str:
        return f'{{"e": "think", "id": 1, "seq": {seq}}}\n'

    def test_appends_in_seq_order(self):
        for seq in range(1, 31):
            self.journal.append("run-a", seq, self.line(seq))
            self.journal.append("run-b", seq, self.line(seq))
        self.assertTrue(self.journal.flush())
        # tail reads past a cursor: the per-key isolation and the order
        self.assertEqual(
            [json.loads(item)["seq"] for item in self.journal.tail("run-a", 10)],
            list(range(11, 31)),
        )
        self.assertEqual(len(self.journal.tail("run-b", 0)), 30)

    def test_tail_flushes_first(self):
        # a reader never misses a settled batch: tail waits for the writer
        for seq in range(1, 101):
            self.journal.append("run", seq, self.line(seq))
        self.assertEqual(len(self.journal.tail("run", 0)), 100)

    def test_row_cap_stops_a_run(self):
        with mock.patch.object(run_journal, "MAX_LINES_PER_RUN", 5):
            for seq in range(1, 11):
                self.journal.append("run", seq, self.line(seq))
            self.assertTrue(self.journal.flush())
            self.assertEqual(len(self.journal.tail("run", 0)), 5)
            # once capped, later lines never land (the host buffer serves
            # the live reattach instead)
            self.journal.append("run", 11, self.line(11))
            self.assertTrue(self.journal.flush())
            self.assertEqual(self.journal.tail("run", 5), [])

    def test_drop_frees_the_row_count(self):
        self.journal.append("run", 1, self.line(1))
        self.assertTrue(self.journal.flush())
        self.assertEqual(self.journal._counts, {"run": 1})
        self.journal.drop("run")
        # the count is per-run state: it goes with the rows, or a
        # long-lived process would carry one entry per run forever
        self.assertEqual(self.journal._counts, {})

    def test_sweep_frees_the_row_counts(self):
        for key, top in (("gone", 1), ("kept", 3)):
            for seq in range(1, top + 1):
                self.journal.append(key, seq, self.line(seq))
        self.assertTrue(self.journal.flush())
        with mock.patch.object(run_journal, "_MAX_RUNS", 1):
            self.journal.sweep()
        self.assertEqual(self.journal.tail("gone", 0), [])
        self.assertEqual(self.journal._counts, {"kept": 3})

    def test_sweep_rank_and_age(self):
        for key, top in (("old", 3), ("mid", 6), ("new", 9)):
            for seq in range(1, top + 1):
                self.journal.append(key, seq, self.line(seq))
        self.assertTrue(self.journal.flush())
        # the rank sweep keeps the newest runs by their highest seq
        with mock.patch.object(run_journal, "_MAX_RUNS", 2):
            self.journal.sweep()
        self.assertEqual(self.journal.tail("old", 0), [])
        self.assertEqual(len(self.journal.tail("new", 0)), 9)
        # the age sweep: a row created before the TTL is gone
        with self.journal.DB as conn:
            conn.execute("UPDATE run_journal SET created = 1 WHERE key = 'mid'")
        self.journal.sweep()
        self.assertEqual(self.journal.tail("mid", 0), [])
        self.assertEqual(len(self.journal.tail("new", 0)), 9)

    def test_sweep_on_writer_thread(self):
        for seq in range(1, 4):
            self.journal.append("run", seq, self.line(seq))
        seen: list[str] = []
        sweep_started = threading.Event()
        patcher = mock.patch.object(
            self.journal,
            "sweep",
            side_effect=lambda: (seen.append(threading.current_thread().name), sweep_started.set()),
        )
        with patcher:
            self.journal.request_sweep()
            # the hourly sweep runs on the writer thread, never on the caller
            self.assertTrue(sweep_started.wait(5.0))
        self.assertEqual(seen, ["zjsearch-run-journal"])
        self.assertEqual(len(self.journal.tail("run", 0)), 3)

    def _read_while_writer_blocks(self, patcher, entered: threading.Event, release: threading.Event) -> bool:
        """Append 1-4, let the writer take them and block (inside the
        patched write or sweep), append 5-9, and start a reader: returns
        whether the reader is still waiting while the writer blocks."""
        with patcher:
            for seq in range(1, 5):
                self.journal.append("run", seq, self.line(seq))
            self.assertTrue(entered.wait(5.0))
            for seq in range(5, 10):
                self.journal.append("run", seq, self.line(seq))
            rows: list[list[str]] = []
            reader = threading.Thread(target=lambda: rows.append(self.journal.tail("run", 0)), daemon=True)
            reader.start()
            reader.join(0.2)
            waiting = reader.is_alive()
            release.set()
            reader.join(5.0)
        # the reader waited for the lines appended before its call, and got
        # every one of them once the writer went on
        self.assertEqual(len(rows), 1)
        self.assertEqual([json.loads(item)["seq"] for item in rows[0]], list(range(1, 10)))
        return waiting

    def test_reader_waits_taken_batch(self):
        # the commit is the promise, not the take: a reader must wait for
        # a batch the writer took but has not committed yet
        entered, release = threading.Event(), threading.Event()
        real_write = self.journal._write

        def slow_write(batch):
            if len(batch) <= 4:
                entered.set()
                release.wait(5.0)
            real_write(batch)

        self.assertTrue(
            self._read_while_writer_blocks(
                mock.patch.object(self.journal, "_write", side_effect=slow_write), entered, release
            )
        )

    def test_reader_waits_slow_sweep(self):
        # the first journal use runs the hourly sweep inside the first
        # writer cycle: lines landing during it are not committed yet
        entered, release = threading.Event(), threading.Event()
        real_sweep = self.journal.sweep

        def slow_sweep():
            entered.set()
            release.wait(5.0)
            real_sweep()

        patcher = mock.patch.object(self.journal, "sweep", side_effect=slow_sweep)
        self.journal.request_sweep()
        self.assertTrue(self._read_while_writer_blocks(patcher, entered, release))

    def test_reader_under_live_appender(self):
        # a late collector paging through a run that is still streaming:
        # cursor reads must assemble the whole journal, no gap and no
        # duplicate, whatever the appender does in between -- and every
        # read answers on its own marker (the retired idle-flag flush
        # starved behind an appender that never left the buffer empty)
        stop, counted = threading.Event(), [0]

        def feed():
            seq = 0
            while not stop.is_set():
                for _ in range(20):
                    seq += 1
                    self.journal.append("run", seq, self.line(seq))
                counted[0] = seq
                time.sleep(0.001)

        worker = threading.Thread(target=feed, daemon=True)
        worker.start()
        seen = 0
        try:
            for _ in range(20):
                seen += len(self.journal.tail("run", seen))
                time.sleep(0.005)
        finally:
            stop.set()
            worker.join(5.0)
        self.assertTrue(self.journal.flush())
        self.assertEqual(len(self.journal.tail("run", seen)), counted[0] - seen)

    def test_batches_are_bounded(self):
        sizes: list[int] = []
        entered, release = threading.Event(), threading.Event()
        real_write = self.journal._write

        def recording(batch):
            sizes.append(len(batch))
            if len(sizes) == 1:
                entered.set()
                release.wait(5.0)
            real_write(batch)

        # the writer is held inside its first (small) batch while the rest
        # lands: what it takes afterwards is cut at MAX_BATCH
        with (
            mock.patch.object(self.journal, "_write", side_effect=recording),
            mock.patch.object(run_journal, "MAX_BATCH", 4),
        ):
            for seq in range(1, 11):
                self.journal.append("run", seq, self.line(seq))
            self.assertTrue(entered.wait(5.0))
            release.set()
            self.assertTrue(self.journal.flush())
        self.assertLessEqual(max(sizes), 4)
        self.assertEqual(sum(sizes), 10)

    def test_close_drains_pending(self):
        for seq in range(1, 4):
            self.journal.append("run", seq, self.line(seq))
        self.journal.close()
        # the last drain ran before the writer stopped: a reopen reads it
        reopen = run_journal.RunJournal()
        self.addCleanup(reopen.close)
        self.assertEqual(len(reopen.tail("run", 0)), 3)

    def test_created_index_exists(self):
        row = self.journal.DB.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND name = 'run_journal_created'"
        ).fetchone()
        self.assertIsNotNone(row)


if __name__ == "__main__":
    unittest.main()
