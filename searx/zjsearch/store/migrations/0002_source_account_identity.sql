-- SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

-- 0002: source identity is (account, url_hash), never url_hash alone.
-- The initial index made the same URL uncitable by a second account;
-- the account-scoped composite keeps the unique source row per account.

DROP INDEX IF EXISTS items_source_url;

CREATE UNIQUE INDEX IF NOT EXISTS items_source_account_url
  ON items(account_id, url_hash) WHERE kind = 'source';