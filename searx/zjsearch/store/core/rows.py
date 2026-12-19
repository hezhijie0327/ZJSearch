# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Row shapes and the shared read helpers: every JSON contract the store
returns (items, memories, threads, synthesized run rows) and the batch
fetch behind the settle and the retrieval fusion.  No policy lives here --
only the mapping."""

from __future__ import annotations

import json
import time
import typing as t

from searx.zjsearch.store.core import db

_MAX_INDEX_TEXT = 8000


def now_ms() -> float:
    return float(int(time.time() * 1000))


def _parse_json(value: t.Any, fallback: t.Any) -> t.Any:
    if value is None or value == "":
        return fallback
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _item_json(row, *, full_body: bool = False) -> dict[str, t.Any]:
    tags = _parse_json(row["tags_json"], [])
    return {
        "id": str(row["id"]),
        "kind": str(row["kind"]),
        "threadId": row["thread_id"] or None,
        "runId": row["run_id"] or None,
        "url": row["url"] or None,
        "urlHash": row["url_hash"] or None,
        "host": row["host"] or None,
        "title": str(row["title"] or ""),
        "body": str(row["body"] if full_body else row["head"] or ""),
        "tags": [str(tag) for tag in tags] if isinstance(tags, list) else [],
        "status": str(row["status"] or "done"),
        "n": row["n"],
        "refs": int(row["refs"] or 0),
        "cited": int(row["cited"] or 0),
        "updated": float(row["updated"] or 0),
        "meta": _parse_json(row["meta_json"], {}),
    }


_ITEM_SELECT = """\
SELECT i.id, i.kind, i.thread_id, i.run_id, i.url, i.url_hash, i.host, i.title, i.body, i.head,
       i.tags_json, i.meta_json, i.status, i.n, i.updated,
       (SELECT count(*) FROM citations c
          WHERE c.account_id = i.account_id AND c.source_id = i.id) AS refs,
       (SELECT count(*) FROM citations c
          WHERE c.account_id = i.account_id AND c.source_id = i.id AND c.cited = 1) AS cited
FROM items i"""


def _memory_json(row) -> dict[str, t.Any]:
    return {
        "id": str(row["id"]),
        "kind": str(row["kind"]),
        "content": str(row["body"]),
        "origin": str(row["origin"]),
        "state": str(row["state"]),
        "host": row["host"] or None,
        "tags": _parse_json(row["tags_json"], []) if "tags_json" in row.keys() else [],
        "strength": int(row["strength"] or 1),
        "lastSeen": float(row["last_seen"] or 0),
        "pinned": False,
        "created": float(row["created"] or 0),
        "updated": float(row["updated"] or 0),
    }


def _thread_json(row, modes: list[str] | None = None, topics: list[dict[str, t.Any]] | None = None) -> dict[str, t.Any]:
    keys = row.keys() if hasattr(row, "keys") else ()
    return {
        "id": str(row["id"]),
        "title": str(row["title"] or ""),
        "preview": str(row["preview"] or ""),
        "runs": int(row["runs"] or 0),
        "sources": int(row["sources"] or 0),
        "reports": int(row["reports"] or 0),
        "updated": float(row["updated"] or 0),
        "pinned": False,
        "modes": modes or [],
        "status": str(row["status"] or "") if "status" in keys else "",
        "answered": bool(row["answered"]) if "answered" in keys else True,
        "scheduled": bool(row["scheduled"]) if "scheduled" in keys else False,
        # the follow-up runs' questions (the row's expandable sub-research)
        "topics": topics or [],
    }


def _run_json(row) -> dict[str, t.Any]:
    """A run as the UI's ``kind='run'`` knowledge row: runs live in their
    own table, the directory's kind/tag listings synthesize the same
    contract every other item speaks."""
    answer = str(row["answer"] or "")
    tags = _parse_json(row["tags_json"], [])
    return {
        "id": f"run:{row['id']}",
        "kind": "run",
        "threadId": str(row["thread_id"] or "") or None,
        "runId": str(row["id"]),
        "url": None,
        "urlHash": None,
        "host": None,
        "title": str(row["q"] or ""),
        "body": answer,
        "tags": [str(tag) for tag in tags] if isinstance(tags, list) else [],
        "status": str(row["status"] or ""),
        "n": int(row["run_no"] or 0),
        "refs": 0,
        "cited": 0,
        "updated": float(row["settled_at"] or row["started_at"] or 0),
        "meta": {"mode": row["mode"] or "", "model": row["model"] or ""},
    }


def _rows_by_ids(ids: list[str]) -> dict[str, t.Any]:
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    rows = db.read(f"{_ITEM_SELECT} WHERE i.account_id = ? AND i.id IN ({placeholders})", [db.current_account(), *ids])
    return {str(row["id"]): row for row in rows}


def _memories_by_ids(ids: list[str]) -> dict[str, t.Any]:
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    rows = db.read(
        f"SELECT * FROM memories WHERE account_id = ? AND id IN ({placeholders})", [db.current_account(), *ids]
    )
    return {str(row["id"]): row for row in rows}


def _sections_payload(sections: t.Any, report: t.Any) -> dict[str, t.Any]:
    if isinstance(sections, dict) and ("texts" in sections or "think" in sections):
        return {"texts": sections.get("texts") or {}, "think": sections.get("think") or {}, "report": report}
    return {"texts": sections or {}, "think": {}, "report": report}
