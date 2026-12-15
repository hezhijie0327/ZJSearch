-- The per-account preference document: the /preferences form's settings
-- live here instead of cookies (see searx/zjsearch/prefs.py).  The value
-- is the cookie-shaped dict the upstream Preferences serializer produces,
-- so the same parse_dict path reads it back.
CREATE TABLE IF NOT EXISTS prefs (
  account_id   TEXT NOT NULL,
  data         TEXT NOT NULL,
  updated      REAL NOT NULL,
  PRIMARY KEY (account_id));