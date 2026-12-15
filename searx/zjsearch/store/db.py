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

from searx.zjsearch.store import config

_DB_NAME = "zjsearch.db"
_DB_SCHEMA = 3

_DB: "KnowledgeDB | None" = None
_DB_LOCK = threading.Lock()
_WRITE_LOCK = threading.RLock()


class KnowledgeDB(SQLiteAppl):
    DB_SCHEMA = _DB_SCHEMA

    DDL_CREATE_TABLES = {
        "threads": """\
CREATE TABLE IF NOT EXISTS threads (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id           TEXT NOT NULL,
  title        TEXT NOT NULL DEFAULT '',
  title_manual INTEGER NOT NULL DEFAULT 0,
  preview      TEXT NOT NULL DEFAULT '',
  created      REAL NOT NULL,
  updated      REAL NOT NULL,
  PRIMARY KEY (account_id, id))""",
        "runs": """\
CREATE TABLE IF NOT EXISTS runs (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id           TEXT NOT NULL,
  thread_id    TEXT NOT NULL,
  run_no       INTEGER NOT NULL,
  q            TEXT NOT NULL,
  mode         TEXT NOT NULL DEFAULT '',
  model        TEXT,
  status       TEXT NOT NULL DEFAULT 'streaming',
  answer       TEXT NOT NULL DEFAULT '',
  usage_json   TEXT,
  phases_json  TEXT,
  sections_json TEXT,
  tags_json    TEXT NOT NULL DEFAULT '[]',
  started_at   REAL,
  settled_at   REAL,
  PRIMARY KEY (account_id, id))""",
        "run_events": """\
CREATE TABLE IF NOT EXISTS run_events (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  run_id       TEXT NOT NULL,
  seq          INTEGER NOT NULL,
  payload_json TEXT NOT NULL,
  at           REAL NOT NULL,
  PRIMARY KEY (account_id, run_id, seq))""",
        "items": """\
CREATE TABLE IF NOT EXISTS items (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id           TEXT NOT NULL,
  kind         TEXT NOT NULL,
  thread_id    TEXT,
  run_id       TEXT,
  url          TEXT,
  url_hash     TEXT,
  host         TEXT,
  title        TEXT NOT NULL DEFAULT '',
  body         TEXT NOT NULL DEFAULT '',
  head         TEXT NOT NULL DEFAULT '',
  search_text  TEXT NOT NULL DEFAULT '',
  tags_json    TEXT NOT NULL DEFAULT '[]',
  meta_json    TEXT NOT NULL DEFAULT '{}',
  status       TEXT NOT NULL DEFAULT 'done',
  n            INTEGER,
  embed_model  TEXT,
  created      REAL NOT NULL,
  updated      REAL NOT NULL,
  PRIMARY KEY (account_id, id))""",
        "citations": """\
CREATE TABLE IF NOT EXISTS citations (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  run_id       TEXT NOT NULL,
  thread_id    TEXT NOT NULL,
  source_id    TEXT NOT NULL,
  n            INTEGER NOT NULL,
  cited        INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (account_id, run_id, source_id))""",
        "memories": """\
CREATE TABLE IF NOT EXISTS memories (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id           TEXT NOT NULL,
  kind         TEXT NOT NULL,
  body         TEXT NOT NULL,
  origin       TEXT NOT NULL,
  state        TEXT NOT NULL,
  strength     INTEGER NOT NULL DEFAULT 1,
  host         TEXT,
  search_text  TEXT NOT NULL DEFAULT '',
  embed_model  TEXT,
  created      REAL NOT NULL,
  updated      REAL NOT NULL,
  last_seen    REAL NOT NULL,
  PRIMARY KEY (account_id, id))""",
        "attachments": """\
CREATE TABLE IF NOT EXISTS attachments (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id           TEXT NOT NULL,
  run_id       TEXT NOT NULL,
  thread_id    TEXT NOT NULL,
  kind         TEXT NOT NULL,
  mime         TEXT NOT NULL,
  name         TEXT NOT NULL DEFAULT '',
  bytes        INTEGER NOT NULL DEFAULT 0,
  storage_path TEXT NOT NULL,
  created      REAL NOT NULL,
  PRIMARY KEY (account_id, id))""",
        "run_resume": """\
CREATE TABLE IF NOT EXISTS run_resume (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  run_id       TEXT NOT NULL,
  thread_id    TEXT NOT NULL,
  resume_key   TEXT,
  context_json TEXT,
  updated      REAL NOT NULL,
  PRIMARY KEY (account_id, run_id))""",
        "usage_events": """\
CREATE TABLE IF NOT EXISTS usage_events (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  kind          TEXT NOT NULL,
  model         TEXT,
  calls         INTEGER NOT NULL DEFAULT 1,
  input_tokens  INTEGER NOT NULL DEFAULT 0,
  output_tokens INTEGER NOT NULL DEFAULT 0,
  at            REAL NOT NULL)""",
        "meta": """\
CREATE TABLE IF NOT EXISTS meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL)""",
    }

    SQL_INDEXES = (
        "CREATE INDEX IF NOT EXISTS runs_thread ON runs(account_id, thread_id, run_no)",
        "CREATE INDEX IF NOT EXISTS run_events_thread ON run_events(account_id, run_id, seq)",
        "CREATE INDEX IF NOT EXISTS items_kind_updated ON items(account_id, kind, updated DESC)",
        "CREATE INDEX IF NOT EXISTS items_thread ON items(account_id, thread_id, kind)",
        "CREATE INDEX IF NOT EXISTS items_run ON items(run_id, n)",
        "CREATE UNIQUE INDEX IF NOT EXISTS items_source_url ON items(url_hash) WHERE kind = 'source'",
        "CREATE INDEX IF NOT EXISTS citations_thread ON citations(account_id, thread_id, n)",
        "CREATE INDEX IF NOT EXISTS citations_source ON citations(source_id)",
        "CREATE INDEX IF NOT EXISTS memories_order ON memories(account_id, state, last_seen DESC, strength DESC)",
        "CREATE INDEX IF NOT EXISTS attachments_run ON attachments(run_id)",
        "CREATE INDEX IF NOT EXISTS attachments_thread ON attachments(account_id, thread_id)",
        "CREATE INDEX IF NOT EXISTS usage_kind_at ON usage_events(kind, at)",
    )

    def __init__(self) -> None:
        os.makedirs(config.data_path(), exist_ok=True)
        super().__init__(os.path.join(config.data_path(), _DB_NAME))
        # additive migration: pre-tags stores gain the column without a
        # DB_SCHEMA bump (SQLiteAppl would otherwise demand a rebuild)
        try:
            self.DB.execute("ALTER TABLE runs ADD COLUMN tags_json TEXT NOT NULL DEFAULT '[]'")
        except sqlite3.OperationalError:
            pass

    def _connect(self) -> sqlite3.Connection:
        conn = super()._connect()
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def create_schema(self, conn: sqlite3.Connection) -> None:
        super().create_schema(conn)
        with conn:
            for statement in self.SQL_INDEXES:
                conn.execute(statement)


def db() -> KnowledgeDB:
    """The process-wide store instance (lazy: the app boots without one)."""
    global _DB  # pylint: disable=global-statement
    with _DB_LOCK:
        if _DB is None:
            _DB = KnowledgeDB()
    return _DB


def current_account() -> str:
    """The account every row belongs to.  ONE public account today; the
    authentication layer will replace this value -- every table carries
    ``account_id``, every query filters it, and the zvec indexes carry it
    as a field, so multi-account isolation is a value change plus the
    auth lookup, not a schema migration."""
    return "anonymous"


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


def reset() -> None:
    """The library's nuclear option: every business row goes, the schema
    and the store identity stay.  The caller rebuilds the retrieval index
    afterwards (``index.reset()``)."""
    with write_tx() as conn:
        account = current_account()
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
        ):
            conn.execute(f"DELETE FROM {table} WHERE account_id = ?", (account,))