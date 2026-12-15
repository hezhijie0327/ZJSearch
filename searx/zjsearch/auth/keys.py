# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The API-key store (auth-owned rows in the shared SQLite store).

Keys are FULL-capability credentials: a key acts as its owning
account's login.  Only the sha256 hash is stored -- the plaintext is
shown to the user exactly once at creation.
"""

from __future__ import annotations

import time
import typing as t

from searx.zjsearch.auth import service


def _now_ms() -> float:
    return time.time() * 1000


def list_keys(account: str) -> list[dict[str, t.Any]]:
    """The account's keys (metadata only -- never the hash)."""
    from searx.zjsearch.store.core import db  # pylint: disable=import-outside-toplevel

    with db.write_tx() as conn:
        rows = conn.execute(
            "SELECT id, label, created, last_used, revoked FROM api_keys"
            " WHERE account_id = ? AND revoked = 0 ORDER BY created DESC",
            (account,),
        ).fetchall()
    return [
        {"id": r[0], "label": r[1], "created": r[2], "last_used": r[3], "revoked": bool(r[4])}
        for r in rows
    ]


def create_key(account: str, label: str) -> dict[str, t.Any]:
    """Mint one key: the plaintext travels in THIS return value only."""
    from searx.zjsearch.store.core import db  # pylint: disable=import-outside-toplevel

    plaintext = service.new_api_key()
    key_id = service.new_api_key()[5:].replace("-", "")[:24]
    now = _now_ms()
    with db.write_tx() as conn:
        conn.execute(
            "INSERT INTO api_keys (id, account_id, key_hash, label, created, revoked)"
            " VALUES (?, ?, ?, ?, ?, 0)",
            (key_id, account, service.key_hash(plaintext), label[:120], now),
        )
    return {"id": key_id, "label": label[:120], "created": now, "last_used": None, "revoked": False, "key": plaintext}


def revoke_key(account: str, key_id: str) -> bool:
    """Revoke one of the account's keys (idempotent)."""
    from searx.zjsearch.store.core import db  # pylint: disable=import-outside-toplevel

    with db.write_tx() as conn:
        cur = conn.execute(
            "UPDATE api_keys SET revoked = 1 WHERE account_id = ? AND id = ? AND revoked = 0",
            (account, key_id),
        )
        return cur.rowcount > 0
