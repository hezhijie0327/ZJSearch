-- SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

-- 0001: the initial ZJSearch store schema (one folder, account-scoped).

CREATE TABLE IF NOT EXISTS threads (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id           TEXT NOT NULL,
  title        TEXT NOT NULL DEFAULT '',
  title_manual INTEGER NOT NULL DEFAULT 0,
  preview      TEXT NOT NULL DEFAULT '',
  created      REAL NOT NULL,
  updated      REAL NOT NULL,
  PRIMARY KEY (account_id, id));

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
  PRIMARY KEY (account_id, id));

CREATE TABLE IF NOT EXISTS run_events (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  run_id       TEXT NOT NULL,
  seq          INTEGER NOT NULL,
  payload_json TEXT NOT NULL,
  at           REAL NOT NULL,
  PRIMARY KEY (account_id, run_id, seq));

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
  PRIMARY KEY (account_id, id));

CREATE TABLE IF NOT EXISTS citations (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  run_id       TEXT NOT NULL,
  thread_id    TEXT NOT NULL,
  source_id    TEXT NOT NULL,
  n            INTEGER NOT NULL,
  cited        INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (account_id, run_id, source_id));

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
  PRIMARY KEY (account_id, id));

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
  PRIMARY KEY (account_id, id));

CREATE TABLE IF NOT EXISTS run_resume (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  run_id       TEXT NOT NULL,
  thread_id    TEXT NOT NULL,
  resume_key   TEXT,
  context_json TEXT,
  updated      REAL NOT NULL,
  PRIMARY KEY (account_id, run_id));

CREATE TABLE IF NOT EXISTS usage_events (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  kind          TEXT NOT NULL,
  model         TEXT,
  calls         INTEGER NOT NULL DEFAULT 1,
  input_tokens  INTEGER NOT NULL DEFAULT 0,
  output_tokens INTEGER NOT NULL DEFAULT 0,
  at            REAL NOT NULL);

CREATE TABLE IF NOT EXISTS meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL);

CREATE INDEX IF NOT EXISTS runs_thread ON runs(account_id, thread_id, run_no);

CREATE INDEX IF NOT EXISTS run_events_thread ON run_events(account_id, run_id, seq);

CREATE INDEX IF NOT EXISTS items_kind_updated ON items(account_id, kind, updated DESC);

CREATE INDEX IF NOT EXISTS items_thread ON items(account_id, thread_id, kind);

CREATE INDEX IF NOT EXISTS items_run ON items(run_id, n);

CREATE UNIQUE INDEX IF NOT EXISTS items_source_url ON items(url_hash) WHERE kind = 'source';

CREATE INDEX IF NOT EXISTS citations_thread ON citations(account_id, thread_id, n);

CREATE INDEX IF NOT EXISTS citations_source ON citations(source_id);

CREATE INDEX IF NOT EXISTS memories_order ON memories(account_id, state, last_seen DESC, strength DESC);

CREATE INDEX IF NOT EXISTS attachments_run ON attachments(run_id);

CREATE INDEX IF NOT EXISTS attachments_thread ON attachments(account_id, thread_id);

CREATE INDEX IF NOT EXISTS usage_kind_at ON usage_events(kind, at);
