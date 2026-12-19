-- Engine metrics live in the server store's SQLite database: the counter
-- set, the per-engine histograms (bucket rows) and the error recorder.
-- Global (no account column): every user's and every worker's requests
-- aggregate here, and the numbers survive a restart.  Only the admin
-- reset (DELETE /api/v1/stats) wipes them.
CREATE TABLE IF NOT EXISTS engine_metrics_counters (
  key   TEXT PRIMARY KEY,
  value INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS engine_metrics_histograms (
  key   TEXT PRIMARY KEY,
  width REAL NOT NULL,
  size  INTEGER NOT NULL,
  count INTEGER NOT NULL DEFAULT 0,
  sum   REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS engine_metrics_histogram_buckets (
  key    TEXT NOT NULL,
  bucket INTEGER NOT NULL,
  n      INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (key, bucket)
);

CREATE TABLE IF NOT EXISTS engine_metrics_errors (
  engine  TEXT NOT NULL,
  context TEXT NOT NULL,
  count   INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (engine, context)
);