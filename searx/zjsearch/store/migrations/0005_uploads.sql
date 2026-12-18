-- Uploaded attachment bytes awaiting a run: the composer uploads at pick
-- time (one lane for images AND documents), the run references the id and
-- the server builds the model payload (data URL / extracted text) on its
-- own.  Unclaimed rows age out (the upload lane sweeps them).
CREATE TABLE IF NOT EXISTS uploads (
  account_id   TEXT NOT NULL,
  id           TEXT NOT NULL,
  kind         TEXT NOT NULL,
  mime         TEXT NOT NULL,
  name         TEXT NOT NULL DEFAULT '',
  bytes        INTEGER NOT NULL DEFAULT 0,
  storage_path TEXT NOT NULL,
  created      REAL NOT NULL,
  PRIMARY KEY (account_id, id));

CREATE INDEX IF NOT EXISTS uploads_created ON uploads(created);