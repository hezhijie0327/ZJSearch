# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Ordered SQL migrations for the ZJSearch store.

The store's schema is a numbered series of plain SQL files in this
package (``0001_initial.sql``, ``0002_*.sql`` ...).  ``meta.schema_version``
records the last applied number; boot applies every newer file in
order and writes the version as it goes.  Adding a table or a column is
therefore ONE new file -- the application code never learns a version.

Rules for a migration:

- forward-only (the deployment is pre-release and single-owner; a
  rollback is a restore of the folder);
- the file is self-contained DDL/DML (``CREATE TABLE IF NOT EXISTS`` /
  ``ALTER TABLE ... ADD COLUMN``), no Python;
- never edit an applied file -- append the next number instead;
- statements rely on SQLite's transactional DDL; keep each file small
  enough that a failed apply is obvious in the log.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from pathlib import Path

logger = logging.getLogger(__name__)

_DIR = Path(__file__).parent
_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")


def available() -> list[tuple[int, str, Path]]:
    items: list[tuple[int, str, Path]] = []
    for path in sorted(_DIR.glob("*.sql")):
        match = _NAME.match(path.name)
        if match is None:
            continue
        items.append((int(match.group(1)), match.group(2), path))
    return items


def current_version(conn: sqlite3.Connection) -> int:
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    return int(row[0]) if row else 0


def apply(conn: sqlite3.Connection) -> int:
    """Apply every migration newer than the recorded version; returns the
    number applied (0 on a current store)."""
    version = current_version(conn)
    applied = 0
    for number, name, path in available():
        if number <= version:
            continue
        sql = path.read_text(encoding="utf-8")
        try:
            conn.executescript(sql)
        except sqlite3.Error:
            logger.exception("zjsearch store: migration %s_%s failed", number, name)
            raise
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)",
            (str(number),),
        )
        conn.commit()
        version = number
        applied += 1
        logger.info("zjsearch store: applied migration %04d_%s", number, name)
    return applied