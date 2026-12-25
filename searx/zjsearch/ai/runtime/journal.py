# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run journal: the run host's DURABLE SHADOW.

The host's line buffer is process memory -- a deploy, a crash or the
one-hour terminal TTL each take the true ending with them, and a client
that reconnects too late falls back to a findings-handoff restart.  The
journal is the answer to "the run settled while nobody was attached":
every published wire line but a text delta lands in a local SQLite
table (keyed by the run key, ordered by seq), so the late collector can
fetch the attach backlog -- the settle, the report, the sources, every
entry's whole text on its ``close`` -- hours later, across restarts.

Write path: :py:meth:`searx.zjsearch.ai.runtime.host.RunHandle.publish`
calls ``append`` outside its lock, and since 2026-12 that call NEVER
touches the database -- the line joins a pending buffer and a WRITER
THREAD drains it, one ``executemany`` transaction per drain.  The driver
thread used to pay a lock + cap probe + INSERT + commit per wire line on
its own clock (a per-token commit on the hottest path, ~16 us an event
against ~0.6 us batched); now it pays a list append and an event set,
the batches coalesce naturally (whatever queued while the writer was
busy rides one transaction), and the hourly sweep runs on the writer
thread instead of inline on whichever caller crossed the hour.  ``tail``
and ``drop`` flush first, and the flush is a FIFO BARRIER: a flush marker
is queued like a line and the writer sets it once everything queued
ahead of it is committed, so a reader waits for ITS lines on a private
event.  (Waiting on shared buffer state was tried and dropped: an
"idle" flag let a busy appender starve a reader to its whole timeout, a
counted condition let the appender's lock traffic hold the reader off
its own wake-up for tens of seconds.)
a busy appender's lock traffic starve a reader for tens of seconds.)
Read path: the ``/api/v1/runs/journal`` route replays ``seq >
after_seq`` as NDJSON -- the SAME wire format the attach endpoint
serves, consumed by the client's existing fold.  Rows expire
(``JOURNAL_TTL``); a run whose journal is gone is back to the storage
question it always was.

Pure stdlib threading + one SQLiteAppl instance -- no flask, no loop.
"""

import logging
import os
import queue
import sqlite3
import tempfile
import threading
import time
import typing as t

from searx.sqlitedb import SQLiteAppl

logger = logging.getLogger(__name__)

JOURNAL_TTL = 60 * 60 * 72
"""How long a settled run's journal stays fetchable (72 hours) -- the
late collector's window beyond the host's one-hour terminal TTL."""

MAX_LINES_PER_RUN = 20_000
"""Per-run ROW cap: a pathological run must not turn the journal into an
unbounded log.  Text deltas never reach the journal, so a run's rows are
its structure (a balanced run logs a few hundred); past the cap the rows
no-op (the host's in-memory buffer still serves the live reattach)."""

_MAX_RUNS = 512
"""Companion sweep bound: runs older than the newest ``_MAX_RUNS`` are
dropped with their rows regardless of age (an abandoned run's key never
comes back once its TTL lapses -- old keys are dead weight)."""

FLUSH_TIMEOUT = 5.0
"""How long ``flush`` waits for its counted target before a reader
settles for the committed prefix."""

MAX_BATCH = 256
"""The most lines one writer cycle gathers before it commits: a producer
faster than the writer would otherwise grow one batch without bound and
hold every commit (and every flush marker behind it) until a lull."""

_MAX_CONSECUTIVE_FAILURES = 3
"""Failed batches in a row that stop the writer: a dead disk must not log
per batch (the old synchronous path unhooked the journal on its first
failure -- this keeps that spirit on the writer thread)."""

_DB_NAME = "sxng_zjs_run_journal.db"
"""The journal file in the temp dir; rebuild generation ``N > 0`` lives at
the ``.N``-suffixed sibling (see ``_open_or_rebuild``)."""

_GEN = 0
"""The journal file's generation: bumped by every stale-schema rebuild."""


def _db_path(gen: int) -> str:
    name = _DB_NAME if gen == 0 else _DB_NAME.replace(".db", f".{gen}.db")
    return tempfile.gettempdir() + os.sep + name


_DONE = object()
"""The writer's stop sentinel: queued by ``close()``, so everything
appended before it lands first."""

_SWEEP = object()
"""A sweep request, queued like a line: the writer commits the batch
ahead of it, then sweeps."""


class _Flush:  # pylint: disable=too-few-public-methods
    """A flush barrier: queued like a line, ``done`` is set by the writer
    once everything queued ahead of it is committed (FIFO makes that
    exact) -- the reader waits on this private event and nothing else."""

    __slots__ = ("done",)

    def __init__(self) -> None:
        self.done = threading.Event()


class RunJournal(SQLiteAppl):
    """The journal table: one wire line per row, (key, seq) primary."""

    DB_SCHEMA = 2

    DDL_CREATE_TABLES = {
        "run_journal": """\
CREATE TABLE IF NOT EXISTS run_journal (
  key      TEXT,
  seq      INTEGER,
  line     TEXT,
  created  INTEGER DEFAULT (strftime('%s', 'now')),
  PRIMARY KEY (key, seq))""",  # fmt: skip
        "run_index": """CREATE TABLE IF NOT EXISTS run_index (
  thread_id TEXT,
  account_id TEXT NOT NULL DEFAULT '',
  run_key   TEXT,
  q         TEXT,
  mode      TEXT,
  created   INTEGER DEFAULT (strftime('%s', 'now')),
  PRIMARY KEY (run_key))""",  # fmt: skip
    }

    SQL_INDEX = """INSERT INTO run_index (thread_id, account_id, run_key, q, mode, run_no)
VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT (run_key) DO UPDATE SET q = excluded.q, mode = excluded.mode, run_no = excluded.run_no"""
    SQL_LATEST_FOR_THREAD = """SELECT run_key, q, mode, run_no FROM run_index
WHERE thread_id = ? AND account_id = ? ORDER BY created DESC, rowid DESC LIMIT 1"""
    SQL_APPEND = "INSERT OR IGNORE INTO run_journal (key, seq, line) VALUES (?, ?, ?)"
    SQL_TAIL = "SELECT line FROM run_journal WHERE key = ? AND seq > ? ORDER BY seq"
    SQL_DROP = "DELETE FROM run_journal WHERE key = ?"
    SQL_SWEEP_AGE = "DELETE FROM run_journal WHERE created < ?"
    SQL_SWEEP_RANK = """\
DELETE FROM run_journal WHERE key IN (
  SELECT key FROM run_journal GROUP BY key ORDER BY max(seq) DESC LIMIT -1 OFFSET ?)"""
    SQL_CREATED_INDEX = "CREATE INDEX IF NOT EXISTS run_journal_created ON run_journal(created)"
    """The age sweep's index: ``created`` had none, so the hourly delete
    scanned the whole table.  Idempotent, like the ``run_no`` ALTER below
    -- a lightweight add keeps every pre-existing shadow (a DB_SCHEMA bump
    would unlink 72h of replayable runs for an index)."""

    def __init__(self) -> None:
        super().__init__(_db_path(_GEN))
        self._lock = threading.Lock()
        # the run ORDINAL (B-4): the thread-index replay used to hardcode
        # run 1 while the journal returns the thread's LATEST run -- a
        # replayed run 3 of 3 presented itself as run 1.  A lightweight
        # ALTER keeps every pre-existing shadow (a DB_SCHEMA bump would
        # unlink 72h of replayable runs for a cosmetic field)
        try:
            self.DB.execute("ALTER TABLE run_index ADD COLUMN run_no INTEGER NOT NULL DEFAULT 1")
        except sqlite3.OperationalError:
            pass  # the column already exists
        try:
            self.DB.execute("ALTER TABLE run_index ADD COLUMN account_id TEXT NOT NULL DEFAULT ''")
        except sqlite3.OperationalError:
            pass  # the column already exists
        try:
            with self._lock, self.DB as conn:
                conn.execute(self.SQL_CREATED_INDEX)
        except sqlite3.Error:
            logger.warning("zjsearch run journal: the created index failed", exc_info=True)
        # the writer thread's hand-off: ONE FIFO queue carries the lines,
        # the flush markers and the sweep requests -- the C-implemented
        # SimpleQueue, so appending never touches a Python lock
        self._queue: "queue.SimpleQueue[t.Any]" = queue.SimpleQueue()
        # the rows this process committed per run key (the row cap): freed
        # by ``drop`` and ``sweep`` with the rows, or the dict would carry
        # one entry per run for the process's whole life
        self._counts: dict[str, int] = {}
        self._closed = False
        self._failures = 0
        self._writer = threading.Thread(target=self._writer_loop, daemon=True, name="zjsearch-run-journal")
        self._writer.start()

    def _connect(self) -> sqlite3.Connection:
        # WAL + synchronous=NORMAL: the journal is a RECOVERY SHADOW
        # (72h TTL, rebuildable) -- the default FULL paid one fsync per
        # committed append ON the driver's publish path (every wire line
        # of every run); NORMAL keeps WAL's crash safety and only
        # relaxes power-loss durability, which a shadow does not need.
        conn = super()._connect()
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def index_run(self, account: str, thread_id: str, run_key: str, query: str, mode: str) -> None:
        """Match a run to its OWNER + thread uuid (the reload matcher):
        called once per run at handle registration.  The run's ORDINAL
        derives from the indexed count for the thread (the client numbers
        its runs the same way -- one per registration).  The account is
        stored and every lookup filters on it -- the journal was the one
        accountless surface, its thread-addressed replay answered another
        user's run text on a known uuid."""
        with self._lock, self.DB as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM run_index WHERE account_id = ? AND thread_id = ?",
                (account, thread_id[:64]),
            ).fetchone()
            run_no = int(row[0] if row else 0) + 1
            conn.execute(
                self.SQL_INDEX,
                (thread_id[:64], account, run_key, query[:300], mode[:16], run_no),
            )

    def latest_for_thread(self, account: str, thread_id: str) -> tuple[str, str, str, int] | None:
        """The ACCOUNT's newest journaled run for the thread: ``(run_key,
        q, mode, run_no)``, or ``None`` when this thread has no journaled
        run under this account (another user's uuid answers 404)."""
        with self._lock:
            row = self.DB.execute(self.SQL_LATEST_FOR_THREAD, (thread_id[:64], account)).fetchone()
        return (str(row[0]), str(row[1]), str(row[2]), int(row[3] or 1)) if row else None

    def append(self, key: str, seq: int, line: str) -> None:
        """Queue one wire line for the writer thread.  The documented row
        cap applies per run, enforced by the writer (a capped run's later
        lines never reach a transaction).  This call never waits on the
        database or on a Python lock: the driver's publish path pays one
        ``put``."""
        if self._closed:
            return
        self._queue.put((key, seq, line))

    def flush(self, timeout: float = FLUSH_TIMEOUT) -> bool:
        """Wait until every line appended before this call is on disk;
        ``False`` on the timeout or a stopped writer (the caller then
        sees the committed prefix).  A FIFO barrier -- the flush marker is
        queued like a line and the writer sets it once everything queued
        ahead of it is committed -- so the reader waits for ITS lines
        only, on a private event."""
        marker = _Flush()
        self._queue.put(marker)
        ok = marker.done.wait(timeout)
        return ok

    def tail(self, key: str, after_seq: int) -> list[str]:
        self.flush()
        with self._lock:
            rows = self.DB.execute(self.SQL_TAIL, (key, after_seq)).fetchall()
        return [str(row[0]) for row in rows]

    def drop(self, key: str) -> None:
        """A run's rows go, and its row-cap count with them."""
        self.flush()
        with self._lock, self.DB as conn:
            conn.execute(self.SQL_DROP, (key,))
            self._counts.pop(key, None)

    def sweep(self) -> None:
        """The TTL + rank sweep: rows past ``JOURNAL_TTL`` go, and beyond
        the newest ``_MAX_RUNS`` runs everything goes too.  Runs on the
        writer thread (``request_sweep``), which holds the lock for its
        whole run instead of a request or driver thread."""
        with self._lock, self.DB as conn:
            with conn:
                conn.execute(self.SQL_SWEEP_AGE, (int(time.time()) - JOURNAL_TTL,))
                conn.execute(self.SQL_SWEEP_RANK, (_MAX_RUNS,))
            leftover = conn.execute("SELECT count(*) FROM run_journal").fetchone()
            # the row-cap counts follow the rows: a swept run frees its entry
            live = {str(row[0]) for row in conn.execute("SELECT DISTINCT key FROM run_journal")}
            self._counts = {key: count for key, count in self._counts.items() if key in live}
        logger.debug(
            "zjsearch run journal: swept, %s rows remain",
            leftover[0] if leftover else "?",
        )

    def request_sweep(self) -> None:
        """Hand the sweep to the writer thread: it holds the journal lock
        for its whole run (measured ~0.4 s at one million rows), and the
        old piggyback ran it inline on whichever caller crossed the hour
        -- a driver thread's publish stalled behind it."""
        self._queue.put(_SWEEP)

    def close(self) -> None:
        """Stop the writer after a last drain (the stale-schema rebuild
        discards its first candidate): the stop sentinel is queued, so
        everything appended before this call lands first."""
        self._closed = True
        self._queue.put(_DONE)
        self._writer.join(timeout=5.0)

    def _writer_loop(self) -> None:
        """One cycle per wake: everything queued so far, committed in
        batches, with the flush markers and sweep requests answered in
        order; the stop sentinel ends the loop once its own batch
        landed."""
        while True:
            item = self._queue.get()
            try:
                if self._cycle(item):
                    return
            except Exception:  # pylint: disable=broad-except
                # the journal is a shadow: a broken cycle is logged, never
                # the run's critical path -- the queue keeps draining
                logger.exception("zjsearch run journal: a writer cycle failed")

    def _cycle(self, item: t.Any) -> bool:
        """Drain the queue starting at ``item`` (already taken): lines
        gather into one batch, a flush marker commits the batch ahead of
        it and is answered, a sweep request commits and sweeps, the stop
        sentinel commits and reports ``True``.  A full batch is committed
        and the cycle ends -- the next ``get()`` returns at once while
        the queue is busy, so a fast producer slows the commits to the
        batch size and nothing more."""
        batch: list[tuple[str, int, str]] = []
        stopped = False
        while True:
            if item is _DONE:
                stopped = True
            elif isinstance(item, _Flush):
                if batch:
                    self._write(batch)
                    batch = []
                item.done.set()
            elif item is _SWEEP:
                if batch:
                    self._write(batch)
                    batch = []
                self.sweep()
            else:
                batch.append(item)
            if stopped or len(batch) >= MAX_BATCH:
                break
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                break
        if batch:
            self._write(batch)
        return stopped

    def _write(self, batch: list[tuple[str, int, str]]) -> None:
        """One batch, one transaction.  The row cap is judged per line
        against the rows this process already committed for the run (the
        wire ``seq`` is no longer the row ordinal -- text deltas are not
        journaled), so a batch never overshoots and the counts move only
        once the batch is committed.  A failing batch is dropped with a
        warning -- the journal is a shadow, never the run's critical path
        -- and repeated failures stop the writer (later lines are refused
        at the queue)."""
        try:
            with self._lock:
                with self.DB as conn:
                    rows = []
                    accepted: dict[str, int] = {}
                    for key, seq, line in batch:
                        if self._counts.get(key, 0) + accepted.get(key, 0) >= MAX_LINES_PER_RUN:
                            continue
                        accepted[key] = accepted.get(key, 0) + 1
                        rows.append((key, seq, line))
                    conn.executemany(self.SQL_APPEND, rows)
                # committed: the counts move now, under the same lock a
                # drop or a sweep takes, so a freed count cannot come back
                for key, number in accepted.items():
                    self._counts[key] = self._counts.get(key, 0) + number
            self._failures = 0
        except sqlite3.Error:
            self._failures += 1
            logger.warning(
                "zjsearch run journal: batch append failed (%d in a row)",
                self._failures,
                exc_info=True,
            )
            if self._failures >= _MAX_CONSECUTIVE_FAILURES:
                logger.error("zjsearch run journal: writer stopped after repeated failures")
                self._closed = True
                self._queue.put(_DONE)


_JOURNAL: RunJournal | None = None
_JOURNAL_LOCK = threading.Lock()
_SWEPT_AT = 0.0
_SWEEP_INTERVAL = 3600.0
"""The sweep cadence: once an HOUR (not once per process -- a long-lived
worker used to sweep only its first caller forever, letting the SQLite
shadow grow past the documented TTL and run cap)."""


def _unlink_db(path: str) -> None:
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(path + suffix)
        except OSError:
            pass


def _open_or_rebuild() -> RunJournal:
    """Open the journal; a pre-bump schema file (SQLiteAppl raises on the
    version mismatch) is deleted and the journal REOPENS AT THE NEXT
    GENERATION -- the journal is a durable SHADOW (the source of truth
    lives in the client's store), so losing the old rows beats wedging
    every run registration on a stale file.  The GENERATION MOVE (not a
    same-path delete) is load-bearing: SQLiteAppl hands out THREAD-LOCAL
    connections cached by db url, so after the delete every thread that
    already touched the journal holds a live session on the ORPHANED
    inode -- a rebuilt instance on the same path would answer through
    exactly such a session (stale properties re-read, ``init`` poisoned
    by its set-first-then-verify flag, ``no such table: run_index``
    forever).  A new path forces every thread to reconnect; the fresh
    file's first connect creates the full schema."""
    # the generation counter IS process-wide state
    global _GEN  # pylint: disable=global-statement
    candidate = RunJournal()
    try:
        candidate.DB.execute("SELECT 1 FROM run_index LIMIT 1").fetchone()
        return candidate
    except sqlite3.DatabaseError:
        logger.warning(
            "zjsearch run journal: stale schema -- rebuilding at generation %s",
            _GEN + 1,
        )
        candidate.close()
        _unlink_db(_db_path(_GEN))
        _GEN += 1
        return RunJournal()


def journal() -> RunJournal:
    """The process-wide journal (lazy -- SQLiteAppl connects on first
    use).  A caller also requests the stale-row sweep when the hour since
    the last one is up (the shadow stays inside the documented TTL + run
    cap on a long-lived process); the writer thread runs it."""
    # the process-wide singleton
    global _JOURNAL, _SWEPT_AT  # pylint: disable=global-statement
    with _JOURNAL_LOCK:
        if _JOURNAL is None:
            _JOURNAL = _open_or_rebuild()
        now = time.monotonic()
        if now - _SWEPT_AT >= _SWEEP_INTERVAL:
            _SWEPT_AT = now
            _JOURNAL.request_sweep()
        return _JOURNAL
