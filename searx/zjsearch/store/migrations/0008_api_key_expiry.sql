-- API keys may carry an optional expiry (NULL = never expires).  Times are
-- epoch milliseconds, matching created/last_used.
ALTER TABLE api_keys ADD COLUMN expires_at REAL;