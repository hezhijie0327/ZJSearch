# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The share rows' CRUD and the live payload assembly.

The token is the credential: 144 bits of ``secrets`` randomness riding the
url path.  It is stored RAW on purpose -- the API keys hash at rest because
a key acts as its whole account's login, while a share token exposes
exactly one thread that already sits in this same database; hashing would
only break the share dialog's re-copy.  Every resolve re-checks the
thread's existence under the share's own account: a deleted thread kills
its links even before (and without) the cascade delete running.

The content is NEVER snapshotted: ``load_content`` reads the thread's
current event log + attachments through ``auth.service.run_as``, so a
shared link follows the thread's life (follow-ups included) and the rows
stay tiny.
"""

from __future__ import annotations

import secrets
import time
import typing as t

from searx.zjsearch.store.core import db
from searx.zjsearch.store.services import reads

TOKEN_BYTES = 18
"""144 bits of entropy: the token is the ONLY gate on a public link."""

MAX_PER_THREAD = 20
"""One thread's share list cap (a stale dialog cannot farm the table)."""


def _status(row: t.Any) -> str:
    if row["revoked"] is not None:
        return "revoked"
    if row["expires"] is not None and row["expires"] <= time.time():
        return "expired"
    return "active"


def _row_dict(row: t.Any) -> dict[str, t.Any]:
    return {
        "id": str(row["id"]),
        "threadId": str(row["thread_id"]),
        "token": str(row["token"]),
        "created": float(row["created"] or 0),
        "expires": float(row["expires"]) if row["expires"] is not None else None,
        "revoked": float(row["revoked"]) if row["revoked"] is not None else None,
        "status": _status(row),
    }


def create(thread_id: str, expires: float | None) -> dict[str, t.Any]:
    """Mint one share link for a thread of the CURRENT account.  The thread
    must exist (there is nothing to share otherwise); no content is copied
    here -- a live link serves the thread's state at fetch time."""
    account = db.current_account()
    if not db.read_one("SELECT id FROM threads WHERE account_id = ? AND id = ?", (account, thread_id)):
        raise LookupError("thread not found")
    if len(db.read("SELECT id FROM thread_shares WHERE account_id = ? AND thread_id = ?", (account, thread_id))) >= (
        MAX_PER_THREAD
    ):
        raise ValueError("too many shares for this thread")
    now = time.time()
    share_id = secrets.token_hex(8)
    token = secrets.token_urlsafe(TOKEN_BYTES)
    with db.write_tx() as conn:
        conn.execute(
            "INSERT INTO thread_shares (account_id, id, thread_id, token, created, expires)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (account, share_id, thread_id, token, now, expires),
        )
    return {
        "id": share_id,
        "threadId": thread_id,
        "token": token,
        "created": now,
        "expires": expires,
        "revoked": None,
        "status": "active",
    }


def list_for(thread_id: str) -> list[dict[str, t.Any]]:
    """One thread's shares, newest first (the dialog's list face)."""
    rows = db.read(
        "SELECT * FROM thread_shares WHERE account_id = ? AND thread_id = ? ORDER BY created DESC",
        (db.current_account(), thread_id),
    )
    return [_row_dict(row) for row in rows]


def revoke(share_id: str) -> bool:
    """Revoke one share of the CURRENT account (idempotent: an already
    revoked share answers success)."""
    if not db.read_one(
        "SELECT id FROM thread_shares WHERE account_id = ? AND id = ?", (db.current_account(), share_id)
    ):
        return False
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE thread_shares SET revoked = ? WHERE account_id = ? AND id = ? AND revoked IS NULL",
            (time.time(), db.current_account(), share_id),
        )
    return True


def load_content(token: str) -> dict[str, t.Any] | None:
    """Resolve a public token to the thread's LIVE replay payload: the
    event log + the attachments -- the visitor's SharePage folds them
    through the same reducer the owner's thread page uses.  Cross-account
    by definition: the share row names the owning account and the reads
    run under it (the sanctioned ``run_as`` lane)."""
    row = db.read_one("SELECT * FROM thread_shares WHERE token = ?", (token,))
    if row is None or _status(row) != "active":
        return None
    account = str(row["account_id"])
    thread_id = str(row["thread_id"])

    from searx.zjsearch.auth import service as auth_service  # pylint: disable=import-outside-toplevel,cyclic-import

    def _read() -> dict[str, t.Any] | None:
        if not db.read_one("SELECT id FROM threads WHERE account_id = ? AND id = ?", (account, thread_id)):
            return None
        return {
            "threadId": thread_id,
            "events": reads.run_events(thread_id=thread_id),
            "attachments": reads.load_attachments(thread_id),
        }

    return auth_service.run_as(account, _read)
