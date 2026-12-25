# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Uploaded attachment bytes waiting for a run.

The composer uploads at PICK time (`POST /api/v1/files/upload`): the bytes
(or the converted text) land here under an opaque id, and the run's
payload carries only the id.  Two consequences worth the table:

- the run POST is small -- a four-image question used to ship megabytes of
  base64 in the request body;
- the model payload (a data URL for an image, the markdown for a document)
  is built SERVER-side from the stored bytes, so the client never holds
  the authoritative copy.

An upload that never starts a run is swept after ``UPLOAD_TTL_HOURS``
(the sweep runs at each upload, so a deployment that stops uploading
keeps nothing extra).
"""

from __future__ import annotations

import os
import time
import typing as t
import uuid

from searx.zjsearch.store import config
from searx.zjsearch.store.core import db

UPLOAD_TTL_HOURS = 24


def _root() -> str:
    path = os.path.join(config.data_path(), "uploads")
    os.makedirs(path, exist_ok=True)
    return path


def _sweep() -> None:
    """Drop uploads nothing claimed: rows AND their files."""
    cutoff = time.time() - UPLOAD_TTL_HOURS * 3600
    rows = db.read("SELECT account_id, id, storage_path FROM uploads WHERE created < ?", (cutoff,))
    if not rows:
        return
    with db.write_tx() as conn:
        for row in rows:
            conn.execute(
                "DELETE FROM uploads WHERE account_id = ? AND id = ?",
                (str(row["account_id"]), str(row["id"])),
            )
            try:
                os.unlink(str(row["storage_path"]))
            except OSError:
                pass


def save(kind: str, mime: str, name: str, raw: bytes) -> dict[str, t.Any]:
    """Store one upload and return its descriptor ``{id, kind, mime, name,
    bytes}``.  The account is the request's (the store binds it)."""
    _sweep()
    upload_id = uuid.uuid4().hex
    path = os.path.join(_root(), upload_id)
    with open(path, "wb") as handle:
        handle.write(raw)
    try:
        with db.write_tx() as conn:
            conn.execute(
                """INSERT INTO uploads (account_id, id, kind, mime, name, bytes, storage_path, created)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (db.current_account(), upload_id, kind, mime, name[:200], len(raw), path, time.time()),
            )
    except Exception:
        # the sweep iterates DB rows -- an orphaned file would never be
        # reclaimed; undo the write and let the caller see the failure
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    return {"id": upload_id, "kind": kind, "mime": mime, "name": name[:200], "bytes": len(raw)}


def load(upload_id: str) -> dict[str, t.Any] | None:
    """The caller's upload: descriptor + ``raw`` bytes (the account filter
    is the authorization -- another account's id does not resolve)."""
    row = db.read_one(
        "SELECT id, kind, mime, name, bytes, storage_path FROM uploads WHERE account_id = ? AND id = ?",
        (db.current_account(), upload_id),
    )
    if row is None:
        return None
    try:
        with open(str(row["storage_path"]), "rb") as handle:
            raw = handle.read()
    except OSError:
        return None
    return {
        "id": str(row["id"]),
        "kind": str(row["kind"]),
        "mime": str(row["mime"]),
        "name": str(row["name"]),
        "bytes": int(row["bytes"] or 0),
        "raw": raw,
    }
