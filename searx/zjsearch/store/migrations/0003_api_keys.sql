-- API keys: bearer credentials for the /api/v1 surface.  A key acts as
-- its owning account's login (full capability); only the sha256 hash is
-- stored, the plaintext is shown once at creation.
CREATE TABLE IF NOT EXISTS api_keys (
  id TEXT NOT NULL,
  account_id TEXT NOT NULL,
  key_hash TEXT NOT NULL UNIQUE,
  label TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,
  last_used REAL,
  revoked INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (account_id, id)
);
