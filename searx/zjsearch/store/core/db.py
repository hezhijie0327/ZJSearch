# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ZJSearch server store's relational side (SQLite, WAL).

The ONE server-side database: designed from the product's needs rather
than carried over from the old browser schema:

- ``threads`` / ``runs`` / ``run_events`` -- the research directory, one
  run's rollup and its append-only event stream;
- ``items`` -- one row per citable material (source / document / call /
  task / clarify / template); the canonical source is ``kind='source'``
  with a unique ``url_hash``;
- ``citations`` -- the run -> source relation (replaces the old
  source/source_ref pair);
- ``memories`` -- durable facts/procedures/lessons/gaps;
- ``attachments`` -- metadata only; bytes live on disk under
  ``<data_path>/attachments``;

ONE FOLDER, ONE LIBRARY: ``<data_path>`` holds ``store.db`` (this
database), ``vectors/`` (the zvec indexes) and ``attachments/`` -- a
backup, a migration or a wipe is a single directory operation.
- ``run_resume`` -- the server run key + conversation checkpoint a
  reloaded client needs to reattach;
- ``usage_events`` -- the embedding/rerank spend ledger;
- ``meta`` -- store identity (schema, embedding model/dimensions).

Counters (threads.runs/sources, source refs/cited) are DERIVED at read
time -- SQLite aggregation over a single-user store is cheap and cannot
drift.  The write path is serialized by one process-wide lock; the store
is authoritative, zvec is a rebuildable retrieval index.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager

from searx.sqlitedb import SQLiteAppl

from searx.zjsearch.store import migrations

from searx.zjsearch.store import config

_DB_NAME = "zjsearch.db"
_DB_SCHEMA = 1

_DB: "KnowledgeDB | None" = None
_DB_LOCK = threading.Lock()
_WRITE_LOCK = threading.RLock()


class KnowledgeDB(SQLiteAppl):
    DB_SCHEMA = _DB_SCHEMA

    def __init__(self) -> None:
        os.makedirs(config.data_path(), exist_ok=True)
        super().__init__(os.path.join(config.data_path(), _DB_NAME))

    def _connect(self) -> sqlite3.Connection:
        conn = super()._connect()
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def create_schema(self, conn: sqlite3.Connection) -> None:
        """A fresh store walks the whole migration series (the tables are
        not declared in this class: a new one is ONE new SQL file)."""
        super().create_schema(conn)

    def connect(self) -> sqlite3.Connection:
        """One migration check per CONNECTION (the thread-local sessions
        reuse it): the per-query ``DB`` path must not pay a meta read."""
        conn = super().connect()
        migrations.apply(conn)
        return conn


def db() -> KnowledgeDB:
    """The process-wide store instance (lazy: the app boots without one)."""
    global _DB  # pylint: disable=global-statement
    if _DB is not None:  # the steady path never takes the init lock
        return _DB
    with _DB_LOCK:
        if _DB is None:
            _DB = KnowledgeDB()
    return _DB


def current_account() -> str:
    """The account every row belongs to.  The AUTH PACKAGE owns the
    value (the request's session/bearer identity, bound into a
    contextvar by ``auth.route``'s before_request); background
    executors (the run driver, the projection's defer queue, the
    embedding/tag workers) capture it at submit time and restore via
    ``auth.service.run_as`` -- see AGENTS.md's auth section.  Out-of-tree
    callers without a bound context get the shared public account."""
    from searx.zjsearch.auth import service as auth_service  # pylint: disable=import-outside-toplevel,cyclic-import

    return auth_service.current_account()


def read(sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
    return list(db().DB.execute(sql, params).fetchall())


def read_one(sql: str, params: tuple | list = ()) -> sqlite3.Row | None:
    return db().DB.execute(sql, params).fetchone()


@contextmanager
def write_tx():
    """One serialized write transaction: the process-wide lock keeps two
    Flask threads from interleaving a settle's statements."""
    with _WRITE_LOCK:
        conn = db().DB
        with conn:
            yield conn


def reset(account: str | None = None) -> None:
    """The library's nuclear option: every business row of ``account``
    (default: the current one) goes, the schema and the store identity
    stay.  The caller rebuilds the retrieval index afterwards
    (``index.reset_account(account)``)."""
    with write_tx() as conn:
        account = account or current_account()
        for table in (
            "citations",
            "run_events",
            "runs",
            "items",
            "memories",
            "attachments",
            "run_resume",
            "usage_events",
            "threads",
            "schedule_runs",
            "schedules",
            "thread_shares",
        ):
            conn.execute(f"DELETE FROM {table} WHERE account_id = ?", (account,))
