-- SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

-- 0009: the account profile row -- the display name and the avatar.
-- ``source_display`` is the name the login provider returned (email /
-- preferred_username, refreshed at every login) and ``avatar_source``
-- its picture URL; some OIDC providers (Cloudflare Zero Trust) return
-- no usable name or picture at all.  ``display_name`` is the user's OWN
-- edit and ``avatar_blob`` their own upload (small -- the client
-- downscales to 256px -- so it stays inside the ONE store file, no
-- second file surface to back up or wipe, with its mimetype and an
-- mtime that versions the served URL's cache busting).  Resolution is
-- custom first, source second -- the same ladder for both.

CREATE TABLE IF NOT EXISTS accounts (
  account_id TEXT PRIMARY KEY,
  display_name TEXT NOT NULL DEFAULT '',
  source_display TEXT NOT NULL DEFAULT '',
  avatar_source TEXT NOT NULL DEFAULT '',
  avatar_blob BLOB,
  avatar_type TEXT NOT NULL DEFAULT '',
  avatar_updated REAL NOT NULL DEFAULT 0,
  updated REAL NOT NULL DEFAULT 0
);
