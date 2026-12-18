-- SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

-- 0007: scheduled AI research tasks (cron) and their run history.

CREATE TABLE IF NOT EXISTS schedules (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id           TEXT NOT NULL,
  name         TEXT NOT NULL DEFAULT '',
  kind         TEXT NOT NULL DEFAULT 'ai',
  enabled      INTEGER NOT NULL DEFAULT 1,
  cron         TEXT NOT NULL,
  timezone     TEXT NOT NULL DEFAULT 'UTC',
  spec_json    TEXT NOT NULL DEFAULT '{}',
  next_run_at  REAL,
  last_run_at  REAL,
  last_status  TEXT NOT NULL DEFAULT '',
  created      REAL NOT NULL,
  updated      REAL NOT NULL,
  PRIMARY KEY (account_id, id));

CREATE TABLE IF NOT EXISTS schedule_runs (
  account_id   TEXT NOT NULL DEFAULT 'anonymous',
  id           TEXT NOT NULL,
  schedule_id  TEXT NOT NULL,
  trigger      TEXT NOT NULL DEFAULT 'cron',
  scheduled_for REAL,
  started_at   REAL NOT NULL,
  finished_at  REAL,
  status       TEXT NOT NULL DEFAULT 'running',
  thread_id    TEXT,
  run_id       TEXT,
  summary      TEXT NOT NULL DEFAULT '',
  detail_json  TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (account_id, id));

CREATE INDEX IF NOT EXISTS schedules_due ON schedules(enabled, next_run_at);

CREATE INDEX IF NOT EXISTS schedule_runs_schedule ON schedule_runs(account_id, schedule_id, started_at DESC);