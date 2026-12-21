-- The public share links for AI research threads: one row per share, the
-- token IS the credential (the url path carries it -- unguessable random
-- bytes, so no second gate rides on top).  The content is resolved LIVE
-- from the thread at serve time -- a share row never stores the report
-- itself, so a link always shows the thread's current state and dies with
-- it (``writes.delete_thread`` removes the rows; the resolve re-checks the
-- thread anyway).  ``expires`` / ``revoked`` are epoch seconds, NULL =
-- never.
CREATE TABLE IF NOT EXISTS thread_shares (
  account_id TEXT NOT NULL,
  id TEXT NOT NULL,
  thread_id TEXT NOT NULL,
  token TEXT NOT NULL,
  created REAL NOT NULL,
  expires REAL,
  revoked REAL,
  PRIMARY KEY (account_id, id)
);

CREATE UNIQUE INDEX IF NOT EXISTS thread_shares_token ON thread_shares(token);
CREATE INDEX IF NOT EXISTS thread_shares_thread ON thread_shares(account_id, thread_id);
