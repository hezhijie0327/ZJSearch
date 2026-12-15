# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The server-side knowledge base's business layer.

One module owns the contract the client speaks: the listing/search/recall
reads, the settle/archive/memory writes, the delete cascades and the
reset.  SQLite is the source of truth; zvec (``index``) is the retrieval
index and is refreshed after every committed write.  The JSON shapes match
the client's existing ``KnowledgeItem`` / ``ThreadSummary`` / ``MemoryRow``
so the UI does not fork.

Retrieval keeps the browser store's shape: per-leg RRF (BM25 + vector),
optional tag expansion, then a cross-encoder rerank of the head -- but the
legs now run on zvec and the rows come back from SQLite in one batch.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import typing as t

from searx.zjsearch.ai.llm import embed as embed_service
from searx.zjsearch.ai.llm import rerank as rerank_service

from searx.zjsearch.store import config, db, index, text

logger = logging.getLogger(__name__)

RRF_K = 60
SEARCH_KINDS = ["source", "document", "call", "task", "clarify", "run"]
LIST_KINDS = ("source", "document")
TAG_KINDS = ("source", "document", "run")
_ITEM_BODY_CHARS = 600
_MAX_INDEX_TEXT = 8000


# --------------------------------------------------------------- helpers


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
       (SELECT count(*) FROM citations c WHERE c.source_id = i.id) AS refs,
       (SELECT count(*) FROM citations c WHERE c.source_id = i.id AND c.cited = 1) AS cited
FROM items i"""


def _memory_json(row) -> dict[str, t.Any]:
    return {
        "id": str(row["id"]),
        "kind": str(row["kind"]),
        "content": str(row["body"]),
        "origin": str(row["origin"]),
        "state": str(row["state"]),
        "host": row["host"] or None,
        "strength": int(row["strength"] or 1),
        "lastSeen": float(row["last_seen"] or 0),
        "pinned": False,
        "created": float(row["created"] or 0),
        "updated": float(row["updated"] or 0),
    }


def _thread_json(row, modes: list[str] | None = None) -> dict[str, t.Any]:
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
    }


def _embed_query(query: str) -> list[float] | None:
    if not query or not embed_service.enabled() or not embed_service.configured():
        return None
    try:
        result = embed_service.run_batch([query], timeout=8.0)
    except Exception as err:  # pylint: disable=broad-exception-caught
        logger.warning("zjsearch knowledge: embedding the query failed: %s", err)
        return None
    if not result:
        return None
    vectors, model, usage = result
    if not vectors:
        return None
    _record_usage("embed", model, usage)
    return list(vectors[0])


def _record_usage(kind: str, model: str | None, usage: dict[str, t.Any] | None) -> None:
    if not usage:
        return
    input_tokens = int(usage.get("input") or usage.get("prompt_tokens") or 0)
    output_tokens = int(usage.get("output") or usage.get("completion_tokens") or 0)
    try:
        with db.write_tx() as conn:
            conn.execute(
                "INSERT INTO usage_events (account_id, kind, model, calls, input_tokens, output_tokens, at)"
                " VALUES (?, ?, ?, 1, ?, ?, ?)",
                (db.current_account(), kind, model or "", input_tokens, output_tokens, _now_ms()),
            )
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def _now_ms() -> float:
    import time  # pylint: disable=import-outside-toplevel

    return float(int(time.time() * 1000))


def _index_item_with_vector(row, vector: list[float] | None) -> None:
    title = str(row["title"] or "")
    head = str(row["head"] or "")
    try:
        index.upsert_items(
            [
                {
                    "account_id": db.current_account(),
                    "id": row["id"],
                    "kind": row["kind"],
                    "thread_id": row["thread_id"] or "",
                    "run_id": row["run_id"] or "",
                    "updated": int(row["updated"] or 0),
                    "text": f"{title}\n{head}".strip()[:_MAX_INDEX_TEXT],
                    "vector": vector,
                }
            ]
        )
    except Exception as err:  # pylint: disable=broad-exception-caught
        logger.warning("zjsearch knowledge: indexing %s failed: %s", row["id"], err)


def _index_memory(row, vector: list[float] | None = None) -> None:
    try:
        index.upsert_memories(
            [
                {
                    "account_id": db.current_account(),
                    "account_id": db.current_account(),
                    "id": row["id"],
                    "kind": row["kind"],
                    "state": row["state"],
                    "text": str(row["body"] or "")[:_MAX_INDEX_TEXT],
                    "vector": vector,
                }
            ]
        )
    except Exception as err:  # pylint: disable=broad-exception-caught
        logger.warning("zjsearch knowledge: indexing memory %s failed: %s", row["id"], err)


# ------------------------------------------------------------------ reads


def list_threads(limit: int = 40, offset: int = 0) -> list[dict[str, t.Any]]:
    rows = db.read(
        """\
SELECT h.id, h.title, h.preview, h.updated,
  (SELECT count(*) FROM runs r WHERE r.thread_id = h.id) AS runs,
  (SELECT count(*) FROM citations c WHERE c.thread_id = h.id) AS sources,
  (SELECT count(*) FROM runs r WHERE r.thread_id = h.id AND r.status = 'done'
     AND r.sections_json IS NOT NULL) AS reports
FROM threads h WHERE h.account_id = ? ORDER BY h.updated DESC LIMIT ? OFFSET ?""",
        (db.current_account(), limit, offset),
    )
    modes: dict[str, list[str]] = {}
    for row in db.read("SELECT thread_id, mode FROM runs WHERE account_id = ? AND mode <> ''", (db.current_account(),)):
        modes.setdefault(str(row["thread_id"]), []).append(str(row["mode"]))
    return [_thread_json(row, sorted(set(modes.get(str(row["id"]), [])))) for row in rows]


def thread_modes() -> dict[str, list[str]]:
    modes: dict[str, list[str]] = {}
    for row in db.read("SELECT thread_id, mode FROM runs WHERE account_id = ? AND mode <> ''", (db.current_account(),)):
        modes.setdefault(str(row["thread_id"]), []).append(str(row["mode"]))
    return {key: sorted(set(value)) for key, value in modes.items()}


def list_reading(limit: int = 40) -> list[dict[str, t.Any]]:
    rows = db.read(
        _ITEM_SELECT + " WHERE i.account_id = ? AND i.kind IN ('source','document') ORDER BY i.updated DESC LIMIT ?",
        (db.current_account(), limit),
    )
    return [_item_json(row) for row in rows]


def list_kind(kind: str, limit: int = 40) -> list[dict[str, t.Any]]:
    if kind == "memory":
        return list_memories(limit)
    rows = db.read(_ITEM_SELECT + " WHERE i.account_id = ? AND i.kind = ? ORDER BY i.updated DESC LIMIT ?",
        (db.current_account(), kind, limit),)
    return [_item_json(row) for row in rows]


def items_by_tag(tag: str, limit: int = 20) -> list[dict[str, t.Any]]:
    rows = db.read(
        _ITEM_SELECT
        + """ WHERE i.account_id = ? AND i.kind IN ('source','document','run')
              AND EXISTS (SELECT 1 FROM json_each(i.tags_json) WHERE json_each.value = ?)
              ORDER BY i.updated DESC LIMIT ?""",
        (db.current_account(), tag, limit),
    )
    return [_item_json(row) for row in rows]


def list_memories(limit: int = 40) -> list[dict[str, t.Any]]:
    rows = db.read(
        "SELECT * FROM memories WHERE account_id = ? ORDER BY last_seen DESC, strength DESC LIMIT ?",
        (db.current_account(), limit),
    )
    return [_memory_json(row) for row in rows]


def templates() -> list[dict[str, t.Any]]:
    rows = db.read("SELECT * FROM items WHERE account_id = ? AND kind='template' ORDER BY created", (db.current_account(),))
    result: list[dict[str, t.Any]] = []
    for row in rows:
        body = _parse_json(row["body"], None)
        if isinstance(body, dict) and isinstance(body.get("sections"), list):
            result.append(body)
        elif isinstance(body, list) and len(body) >= 2:
            result.append({"shape": "report", "sections": body})
    return result


def stats() -> dict[str, t.Any]:
    def scalar(sql: str, params: tuple = ()) -> int:
        params = (db.current_account(), *params)
        row = db.read_one(sql, params)
        return int(row[0] or 0) if row else 0

    usage: dict[str, t.Any] = {"input": 0, "output": 0, "thoughts": 0, "cached": 0, "cache_write": 0}
    has_usage = False
    for row in db.read(
        "SELECT usage_json FROM runs WHERE account_id = ? AND usage_json IS NOT NULL",
        (db.current_account(),),
    ):
        parsed = _parse_json(row["usage_json"], {})
        if not isinstance(parsed, dict):
            continue
        has_usage = True
        for key in ("input", "output", "thoughts", "cached", "cache_write"):
            try:
                usage[key] += int(parsed.get(key) or 0)
            except (TypeError, ValueError):
                continue
    usage_rows = db.read(
        """SELECT kind, count(*) AS calls, COALESCE(sum(input_tokens),0) AS input,
                  COALESCE(sum(output_tokens),0) AS output, max(model) AS model
           FROM usage_events WHERE account_id = ? GROUP BY kind""",
        (db.current_account(),),
    )
    for row in usage_rows:
        kind = str(row["kind"])
        has_usage = True
        usage["input"] += int(row["input"] or 0)
        usage["output"] += int(row["output"] or 0)
        usage[kind] = {
            "calls": int(row["calls"] or 0),
            "input": int(row["input"] or 0),
            "output": int(row["output"] or 0),
            "tokens": int(row["input"] or 0) + int(row["output"] or 0),
            "model": row["model"] or "",
        }
    usage = usage if has_usage else None
    model_row = db.read_one(
        "SELECT embed_model FROM items WHERE account_id = ? AND embed_model IS NOT NULL LIMIT 1",
        (db.current_account(),),
    )
    return {
        "threads": scalar("SELECT count(*) FROM threads WHERE account_id = ?"),
        "runs": scalar("SELECT count(*) FROM runs WHERE account_id = ?"),
        "sources": scalar("SELECT count(*) FROM items WHERE account_id = ? AND kind='source'"),
        "documents": scalar("SELECT count(*) FROM items WHERE account_id = ? AND kind='document'"),
        "memories": scalar("SELECT count(*) FROM memories WHERE account_id = ?"),
        "answers": 0,
        "events": scalar("SELECT count(*) FROM run_events WHERE account_id = ?"),
        "approxBytes": scalar("SELECT COALESCE(sum(length(body)),0) FROM items WHERE account_id = ?"),
        "embedModel": model_row[0] if model_row else None,
        "usage": usage,
    }


def graph(limit: int = 40) -> dict[str, t.Any]:
    rows = db.read(
        """SELECT json_each.value AS tag, count(*) AS uses
FROM items, json_each(items.tags_json)
WHERE items.account_id = ? AND items.kind IN ('source','document','run') AND items.tags_json <> '[]'
GROUP BY json_each.value ORDER BY uses DESC LIMIT ?""",
        (db.current_account(), limit),
    )
    nodes = [{"tag": str(row["tag"]), "uses": int(row["uses"])} for row in rows]
    names = {node["tag"] for node in nodes}
    pairs: dict[tuple[str, str], int] = {}
    for row in db.read("SELECT tags_json FROM items WHERE account_id = ? AND kind IN ('source','document','run')", (db.current_account(),)):
        tags = sorted({str(tag) for tag in _parse_json(row["tags_json"], []) if str(tag) in names})
        for left in range(len(tags)):
            for right in range(left + 1, len(tags)):
                key = (tags[left], tags[right])
                pairs[key] = pairs.get(key, 0) + 1
    edges = [
        {"a": left, "b": right, "w": weight}
        for (left, right), weight in sorted(pairs.items(), key=lambda item: item[1], reverse=True)[:160]
    ]
    return {"nodes": nodes, "edges": edges}


def inspector(thread_id: str) -> dict[str, t.Any]:
    run = db.read_one(
        "SELECT * FROM runs WHERE account_id = ? AND thread_id = ? AND answer <> '' ORDER BY run_no DESC LIMIT 1",
        (db.current_account(), thread_id),
    )
    latest = db.read_one(
        "SELECT * FROM runs WHERE account_id = ? AND thread_id = ? ORDER BY run_no DESC LIMIT 1",
        (db.current_account(), thread_id),
    )
    source_rows = db.read(
        """SELECT c.n, i.url, i.title, i.host, i.head AS content, i.meta_json
FROM citations c JOIN items i ON i.id = c.source_id
WHERE c.account_id = ? AND c.run_id = ? ORDER BY c.n""",
        (db.current_account(), latest["id"]) if latest else (db.current_account(), ""),
    )
    report = None
    sections = None
    section_think = None
    if run:
        sections_map = _parse_json(run["sections_json"], None)
        if isinstance(sections_map, dict):
            if isinstance(sections_map.get("texts"), dict):
                sections = sections_map.get("texts")
                section_think = sections_map.get("think")
            else:
                sections = sections_map
        latest_report = _parse_json(latest["sections_json"], None) if latest else None
        if isinstance(latest_report, dict) and isinstance(latest_report.get("report"), dict):
            report = latest_report["report"]
    return {
        "answer": str(run["answer"]) if run else "",
        "usage": _parse_json(run["usage_json"], None) if run else None,
        "model": run["model"] if run else None,
        "report": report,
        "sections": sections,
        "sectionThink": section_think,
        "sources": [
            {
                "n": int(row["n"]),
                "url": str(row["url"] or ""),
                "title": str(row["title"] or ""),
                "host": str(row["host"] or ""),
                "favicon": _parse_json(row["meta_json"], {}).get("favicon", ""),
                "content": str(row["content"] or ""),
            }
            for row in source_rows
        ],
    }


def item_body(item_id: str) -> str:
    row = db.read_one("SELECT body FROM items WHERE account_id = ? AND id = ?", (db.current_account(), item_id))
    return str(row["body"] or "") if row else ""


# -------------------------------------------------------------- retrieval


def _rrf(score_map: dict[str, float], ids: list[str], weight: float) -> None:
    for rank, item_id in enumerate(ids):
        score_map[item_id] = score_map.get(item_id, 0.0) + weight / (RRF_K + rank + 1)


def _rows_by_ids(ids: list[str]) -> dict[str, t.Any]:
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    rows = db.read(f"{_ITEM_SELECT} WHERE i.account_id = ? AND i.id IN ({placeholders})", [db.current_account(), *ids])
    return {str(row["id"]): row for row in rows}


def recall(query: str, kinds: list[str] | None = None, limit: int = 8, rerank: bool = True) -> list[dict[str, t.Any]]:
    """The hybrid read: BM25 + vector legs fused by RRF (items and, when
    the caller asks for them, memories), then a rerank pass.  Rows come
    back with their full body for the corpus consumers."""
    query = (query or "").strip()
    if not query:
        return []
    kinds = kinds or SEARCH_KINDS
    fetch_n = max(limit * 8, 64)
    want_memory = "memory" in kinds
    item_kinds = [kind for kind in kinds if kind != "memory"]
    scores: dict[str, float] = {}
    memory_scores: dict[str, float] = {}
    if item_kinds:
        text_hits = index.query_items_text(db.current_account(), query, item_kinds, fetch_n)
        _rrf(scores, [item_id for item_id, _ in text_hits], 1.0)
    vector = _embed_query(query)
    if vector and item_kinds:
        vector_hits = index.query_items_vector(db.current_account(), vector, item_kinds, fetch_n)
        _rrf(scores, [item_id for item_id, _ in vector_hits], 1.0)
    if want_memory:
        if query:
            memory_text_hits = index.query_memories_text(db.current_account(), query, fetch_n)
            _rrf(memory_scores, [item_id for item_id, _ in memory_text_hits], 1.0)
        if vector:
            memory_vector_hits = index.query_memories_vector(db.current_account(), vector, fetch_n)
            _rrf(memory_scores, [item_id for item_id, _ in memory_vector_hits], 1.0)
    merged: list[tuple[str, float, str]] = [
        (item_id, score, "item") for item_id, score in scores.items()
    ] + [(item_id, score, "memory") for item_id, score in memory_scores.items()]
    if not merged:
        return []
    merged.sort(key=lambda row: row[1], reverse=True)
    merged = merged[:limit]
    item_ids = [row[0] for row in merged if row[2] == "item"]
    memory_ids = [row[0] for row in merged if row[2] == "memory"]
    rows = _rows_by_ids(item_ids)
    memory_rows = _memories_by_ids(memory_ids)
    result: list[dict[str, t.Any]] = []
    for item_id, _score, kind in merged:
        if kind == "item" and item_id in rows:
            result.append(_item_json(rows[item_id], full_body=True))
        elif kind == "memory" and item_id in memory_rows:
            row = memory_rows[item_id]
            result.append(
                {
                    "id": str(row["id"]),
                    "kind": "memory",
                    "threadId": None,
                    "runId": None,
                    "url": None,
                    "urlHash": None,
                    "host": row["host"] or None,
                    "title": "",
                    "body": str(row["body"] or ""),
                    "tags": [],
                    "status": str(row["state"] or "active"),
                    "n": None,
                    "refs": 0,
                    "cited": 0,
                    "updated": float(row["updated"] or 0),
                    "meta": {"mkind": row["kind"], "origin": row["origin"], "state": row["state"], "strength": row["strength"]},
                }
            )
    if rerank and len(result) >= 2 and rerank_service.enabled() and rerank_service.configured():
        result = _rerank(query, result)
    return result


def _memories_by_ids(ids: list[str]) -> dict[str, t.Any]:
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    rows = db.read(f"SELECT * FROM memories WHERE account_id = ? AND id IN ({placeholders})", [db.current_account(), *ids])
    return {str(row["id"]): row for row in rows}


def _rerank(query: str, rows: list[dict[str, t.Any]]) -> list[dict[str, t.Any]]:
    try:
        docs = [f"{row['title']} — {row['body'][:400]}" for row in rows[:16]]
        outcome = rerank_service.rerank(query, docs)
    except Exception as err:  # pylint: disable=broad-exception-caught
        logger.warning("zjsearch knowledge: rerank failed: %s", err)
        return rows
    if not outcome:
        return rows
    order, tokens = outcome
    if not order or len(order) != len(docs):
        return rows
    _record_usage("rerank", None, {"input": int(tokens or 0)} if not isinstance(tokens, dict) else tokens)
    head = rows[:16]
    reranked = [head[index] for index in order if index < len(head)]
    return reranked + rows[16:]


def search(query: str, limit: int = 24, kinds: list[str] | None = None) -> list[dict[str, t.Any]]:
    return recall(query, kinds or SEARCH_KINDS, limit, rerank=False)


# --------------------------------------------------------------- writes


def _upsert_thread(conn, thread_id: str, *, title: str | None, preview: str | None, manual: bool, at: float) -> None:
    row = conn.execute(
        "SELECT id, title, title_manual FROM threads WHERE account_id = ? AND id = ?",
        (db.current_account(), thread_id),
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO threads (id, title, title_manual, preview, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
            (thread_id, (title or "")[:160], 1 if manual else 0, (preview or "")[:400], at, at),
        )
        return
    locked = int(row["title_manual"] or 0)
    next_title = row["title"] if locked or not title else title[:160]
    next_preview = (preview or "")[:400] if preview is not None else row["preview"]
    conn.execute(
        "UPDATE threads SET title = ?, preview = ?, updated = ? WHERE id = ?",
        (next_title, next_preview, at, thread_id),
    )


def _upsert_item(conn, item: dict[str, t.Any]) -> None:
    existing = conn.execute(
        "SELECT id FROM items WHERE account_id = ? AND id = ?", (db.current_account(), item["id"])
    ).fetchone()
    if existing is None:
        conn.execute(
            """INSERT INTO items (account_id, id, kind, thread_id, run_id, url, url_hash, host, title, body, head,
                 search_text, tags_json, meta_json, status, n, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                db.current_account(),
                item["id"],
                item["kind"],
                item.get("thread_id"),
                item.get("run_id"),
                item.get("url"),
                item.get("url_hash"),
                item.get("host"),
                item.get("title", ""),
                item.get("body", ""),
                text.head_of(item.get("body", "")),
                item.get("search_text", ""),
                json.dumps(item.get("tags", []), ensure_ascii=False),
                json.dumps(item.get("meta", {}), ensure_ascii=False),
                item.get("status", "done"),
                item.get("n"),
                item.get("created", item["updated"]),
                item["updated"],
            ),
        )
    else:
        conn.execute(
            """UPDATE items SET title=?, body=?, head=?, search_text=?, tags_json=?, meta_json=?,
                 status=?, updated=? WHERE id=?""",
            (
                item.get("title", ""),
                item.get("body", ""),
                text.head_of(item.get("body", "")),
                item.get("search_text", ""),
                json.dumps(item.get("tags", []), ensure_ascii=False),
                json.dumps(item.get("meta", {}), ensure_ascii=False),
                item.get("status", "done"),
                item["updated"],
                item["id"],
            ),
        )


def start_run(payload: dict[str, t.Any]) -> None:
    thread_id = str(payload.get("threadId") or "")
    run_no = int(payload.get("runNo") or 0)
    q = str(payload.get("q") or "")
    at = float(payload.get("startedAt") or _now_ms())
    if not thread_id or run_no <= 0:
        return
    run_id = f"{thread_id}:{run_no}"
    with db.write_tx() as conn:
        _upsert_thread(conn, thread_id, title=q[:160], preview=None, manual=False, at=at)
        conn.execute(
            """INSERT INTO runs (account_id, id, thread_id, run_no, q, mode, model, status, started_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'streaming', ?)
               ON CONFLICT (account_id, id) DO UPDATE SET q=excluded.q, mode=excluded.mode, started_at=excluded.started_at""",
            (db.current_account(), run_id, thread_id, run_no, q[:300], str(payload.get("mode") or ""), payload.get("model"), at),
        )


def settle_run(payload: dict[str, t.Any]) -> None:
    thread_id = str(payload.get("threadId") or "")
    run_no = int(payload.get("runNo") or 0)
    if not thread_id or run_no <= 0:
        return
    run_id = f"{thread_id}:{run_no}"
    q = str(payload.get("q") or "")
    answer = str(payload.get("answer") or "")
    at = float(payload.get("settledAt") or _now_ms())
    started = float(payload.get("startedAt") or at)
    tags = text.unique_tags([*(payload.get("tags") or [])])
    sources = payload.get("sources") or []
    plan = payload.get("plan") or []
    clarify = str(payload.get("clarify") or "")
    events = payload.get("events") or []
    calls = payload.get("calls") or []
    sections = payload.get("sections")
    report = payload.get("report")
    usage = payload.get("usage")
    cited_ns = set(_cited_numbers(answer))
    indexed: list[str] = []

    with db.write_tx() as conn:
        conn.execute(
            """INSERT INTO runs (account_id, id, thread_id, run_no, q, mode, model, status, answer, usage_json,
                 phases_json, tags_json, sections_json, started_at, settled_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (account_id, id) DO UPDATE SET status=excluded.status, answer=excluded.answer,
                 usage_json=excluded.usage_json, phases_json=excluded.phases_json,
                 tags_json=excluded.tags_json, sections_json=excluded.sections_json,
                 settled_at=excluded.settled_at""",
            (
                db.current_account(),
                run_id,
                thread_id,
                run_no,
                q[:300],
                str(payload.get("mode") or ""),
                payload.get("model"),
                str(payload.get("status") or "done"),
                answer,
                json.dumps(usage, ensure_ascii=False) if usage else None,
                json.dumps(payload.get("phases") or [], ensure_ascii=False),
                json.dumps(tags, ensure_ascii=False),
                json.dumps(_sections_payload(sections, report), ensure_ascii=False),
                started,
                at,
            ),
        )
        for event in events:
            seq = int(event.get("n") or 0)
            if seq <= 0:
                continue
            conn.execute(
                "INSERT OR IGNORE INTO run_events (account_id, run_id, seq, payload_json, at) VALUES (?, ?, ?, ?, ?)",
                (db.current_account(), run_id, seq, json.dumps(event.get("data") or event, ensure_ascii=False), float(event.get("occurred_at") or at)),
            )
        _upsert_thread(conn, thread_id, title=q[:160], preview=answer[:400], manual=False, at=at)
        if plan:
            _upsert_item(
                conn,
                {
                    "id": f"task:{run_id}",
                    "kind": "task",
                    "thread_id": thread_id,
                    "run_id": run_id,
                    "title": q[:300],
                    "body": "",
                    "meta": {"items": plan},
                    "status": "done",
                    "n": run_no,
                    "updated": at,
                },
            )
            indexed.append(f"task:{run_id}")
        if clarify:
            _upsert_item(
                conn,
                {
                    "id": f"clarify:{run_id}",
                    "kind": "clarify",
                    "thread_id": thread_id,
                    "run_id": run_id,
                    "title": q[:300],
                    "body": clarify[:4000],
                    "status": "done",
                    "n": run_no,
                    "updated": at,
                },
            )
            indexed.append(f"clarify:{run_id}")
        for index_no, source in enumerate(sources):
            url = str(source.get("url") or "")
            if not url:
                continue
            url_hash = text.url_hash(url)
            source_id = f"src:{url_hash}"
            number = int(source.get("n") or index_no + 1)
            _upsert_item(
                conn,
                {
                    "id": source_id,
                    "kind": "source",
                    "url": url,
                    "url_hash": url_hash,
                    "host": str(source.get("host") or ""),
                    "title": str(source.get("title") or "")[:300],
                    "body": str(source.get("content") or source.get("snippet") or "")[: config.max_body_chars()],
                    "meta": {"favicon": source.get("favicon") or ""},
                    "status": "done",
                    "n": number,
                    "updated": at,
                },
            )
            conn.execute(
                """INSERT INTO citations (account_id, run_id, thread_id, source_id, n, cited) VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (account_id, run_id, source_id) DO UPDATE SET n=excluded.n, cited=excluded.cited""",
                (db.current_account(), run_id, thread_id, source_id, number, 1 if number in cited_ns else 0),
            )
            indexed.append(source_id)
        # THE FINDINGS FLOW-BACK: a fact's tags belong to the sources it
        # cites (the tag graph's whole input) -- merge them onto the
        # canonical rows, capped like every other tag list.
        for finding in payload.get("findings") or []:
            finding_tags = [str(tag) for tag in (finding.get("tags") or []) if str(tag).strip()]
            if not finding_tags:
                continue
            for ref in finding.get("refs") or []:
                try:
                    ref_no = int(ref)
                except (TypeError, ValueError):
                    continue
                cited_row = conn.execute(
                    "SELECT source_id FROM citations WHERE account_id = ? AND run_id = ? AND n = ?",
                    (db.current_account(), run_id, ref_no),
                ).fetchone()
                if cited_row is None:
                    continue
                source_id = str(cited_row["source_id"])
                item_row = conn.execute(
                    "SELECT tags_json FROM items WHERE account_id = ? AND id = ?",
                    (db.current_account(), source_id),
                ).fetchone()
                if item_row is None:
                    continue
                merged = text.unique_tags([*_parse_json(item_row["tags_json"], []), *finding_tags])
                conn.execute(
                    "UPDATE items SET tags_json = ? WHERE account_id = ? AND id = ?",
                    (json.dumps(merged, ensure_ascii=False), db.current_account(), source_id),
                )
        for call in calls:
            call_id = str(call.get("id") or "")
            if not call_id:
                continue
            body = str(call.get("text") or call.get("result") or "")
            item_id = f"call:{run_id}:{call_id}"
            _upsert_item(
                conn,
                {
                    "id": item_id,
                    "kind": "call",
                    "thread_id": thread_id,
                    "run_id": run_id,
                    "title": str(call.get("label") or call.get("tool") or "")[:300],
                    "body": body[: config.max_body_chars()],
                    "meta": {"tool": call.get("tool") or "", "status": call.get("status") or ""},
                    "status": str(call.get("status") or "done"),
                    "n": int(call.get("round") or 0) or None,
                    "updated": at,
                },
            )
            indexed.append(item_id)
    if indexed:
        rows = _rows_by_ids(list(set(indexed)))
        docs = [
            {
                "account_id": db.current_account(),
                "id": row["id"],
                "kind": row["kind"],
                "thread_id": row["thread_id"] or "",
                "run_id": row["run_id"] or "",
                "updated": int(row["updated"] or 0),
                "text": f"{row['title'] or ''}\n{row['head'] or ''}".strip()[:8000],
                "vector": None,
            }
            for row in rows.values()
        ]
        try:
            index.upsert_items(docs)
        except Exception as err:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch knowledge: the settle index batch failed: %s", err)
    kick_embedding()


def _cited_numbers(answer: str) -> list[int]:
    import re  # pylint: disable=import-outside-toplevel

    numbers: list[int] = []
    for match in re.finditer(r"\[(\d+(?:\s*[,\uFF0C]\s*\d+)*)\]", answer or ""):
        for value in re.split(r"[,\uFF0C]", match.group(1)):
            try:
                numbers.append(int(value.strip()))
            except ValueError:
                continue
    return numbers


def archive_document(payload: dict[str, t.Any]) -> None:
    url = str(payload.get("url") or "")
    body = str(payload.get("body") or "")
    if not url or not body:
        return
    url_hash = text.url_hash(url)
    at = _now_ms()
    with db.write_tx() as conn:
        _upsert_item(
            conn,
            {
                "id": f"src:{url_hash}",
                "kind": "source",
                "url": url,
                "url_hash": url_hash,
                "host": str(payload.get("host") or ""),
                "title": str(payload.get("title") or url)[:300],
                "body": body[: config.max_body_chars()],
                "meta": {"crawled": True, "chars": len(body)},
                "status": "done",
                "updated": at,
            },
        )
    row = db.read_one(_ITEM_SELECT + " WHERE i.id = ?", (f"src:{url_hash}",))
    if row:
        _index_item_with_vector(row, None)
    kick_embedding()


def _reinforce_memory_row(account: str, memory_id: str) -> None:
    at = _now_ms()
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE memories SET strength = strength + 1, last_seen = ?, updated = ? WHERE account_id = ? AND id = ?",
            (at, at, account, memory_id),
        )


def save_memory(payload: dict[str, t.Any]) -> dict[str, t.Any] | None:
    body = str(payload.get("content") or payload.get("body") or "").strip()[:300]
    if not body:
        return None
    account = db.current_account()
    # exact-body dedupe first (free), then the cosine near-dup gate: a
    # rephrased fact reinforces the stored row instead of duplicating it
    existing = db.read_one(
        "SELECT id FROM memories WHERE account_id = ? AND body = ?", (account, body)
    )
    if existing is not None:
        _reinforce_memory_row(account, str(existing["id"]))
        row = db.read_one(
            "SELECT * FROM memories WHERE account_id = ? AND id = ?", (account, str(existing["id"]))
        )
        return _memory_json(row) if row else None
    if embed_service.enabled() and embed_service.configured():
        try:
            result = embed_service.run_batch([body], timeout=8.0)
        except Exception:  # pylint: disable=broad-exception-caught
            result = None
        if result:
            vectors, model, usage = result
            _record_usage("embed", model, usage)
            if vectors:
                try:
                    hits = index.query_memories_vector(account, list(vectors[0]), 1)
                except Exception:  # pylint: disable=broad-exception-caught
                    hits = []
                if hits and hits[0][1] < 0.08:  # cosine distance < .08 => cosine > .92
                    _reinforce_memory_row(account, hits[0][0])
                    row = db.read_one(
                        "SELECT * FROM memories WHERE account_id = ? AND id = ?", (account, hits[0][0])
                    )
                    return _memory_json(row) if row else None
    at = _now_ms()
    memory_id = f"mem:{int(at):x}{os.urandom(2).hex()}"
    with db.write_tx() as conn:
        conn.execute(
            """INSERT INTO memories (account_id, id, kind, body, origin, state, strength, host, search_text,
                 created, updated, last_seen) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)""",
            (
                account,
                memory_id,
                str(payload.get("kind") or "fact"),
                body,
                str(payload.get("origin") or "model"),
                str(payload.get("state") or "active"),
                payload.get("host"),
                text.segment_keywords(body),
                at,
                at,
                at,
            ),
        )
    row = db.read_one("SELECT * FROM memories WHERE account_id = ? AND id = ?", (account, memory_id))
    if row:
        _index_memory(row)
        kick_embedding()
        return _memory_json(row)
    return None


def delete_item(item_id: str) -> None:
    if item_id.startswith("run:"):
        _delete_run(item_id[4:])
        return
    with db.write_tx() as conn:
        row = conn.execute(
            "SELECT id, kind, run_id, thread_id FROM items WHERE account_id = ? AND id = ?",
            (db.current_account(), item_id),
        ).fetchone()
        if row is None:
            return
        kind = str(row["kind"])
        if kind == "source":
            conn.execute("DELETE FROM citations WHERE account_id = ? AND source_id = ?", (db.current_account(), item_id))
            conn.execute("DELETE FROM items WHERE account_id = ? AND id = ?", (db.current_account(), item_id))
        elif kind in ("run", "document", "call", "task", "clarify"):
            if row["run_id"]:
                account = db.current_account()
                run_id = row["run_id"]
                conn.execute("DELETE FROM run_events WHERE account_id = ? AND run_id = ?", (account, run_id))
                conn.execute("DELETE FROM runs WHERE account_id = ? AND id = ?", (account, run_id))
                conn.execute("DELETE FROM citations WHERE account_id = ? AND run_id = ?", (account, run_id))
                conn.execute("DELETE FROM items WHERE account_id = ? AND run_id = ?", (account, run_id))
                conn.execute("DELETE FROM attachments WHERE account_id = ? AND run_id = ?", (account, run_id))
                conn.execute("DELETE FROM run_resume WHERE account_id = ? AND run_id = ?", (account, run_id))
            else:
                conn.execute("DELETE FROM items WHERE account_id = ? AND id = ?", (db.current_account(), item_id))
        else:
            conn.execute("DELETE FROM items WHERE account_id = ? AND id = ?", (db.current_account(), item_id))
    try:
        index.delete_items(db.current_account(), [item_id])
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def delete_thread(thread_id: str) -> None:
    account = db.current_account()
    item_ids = [str(row["id"]) for row in db.read("SELECT id FROM items WHERE account_id = ? AND thread_id = ?", (account, thread_id))]
    with db.write_tx() as conn:
        conn.execute("DELETE FROM citations WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute(
            "DELETE FROM run_events WHERE account_id = ? AND run_id IN (SELECT id FROM runs WHERE thread_id = ?)",
            (account, thread_id),
        )
        conn.execute("DELETE FROM runs WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute("DELETE FROM items WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute("DELETE FROM attachments WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute("DELETE FROM run_resume WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute("DELETE FROM threads WHERE account_id = ? AND id = ?", (account, thread_id))
    try:
        index.delete_items(db.current_account(), item_ids)
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def delete_source(url: str) -> None:
    url_hash = text.url_hash(url)
    item_id = f"src:{url_hash}"
    with db.write_tx() as conn:
        conn.execute("DELETE FROM citations WHERE account_id = ? AND source_id = ?", (db.current_account(), item_id))
        conn.execute("DELETE FROM items WHERE account_id = ? AND id = ?", (db.current_account(), item_id))
    try:
        index.delete_items(db.current_account(), [item_id])
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def rename_thread(thread_id: str, title: str) -> None:
    title = (title or "").strip()[:160]
    if not title:
        return
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE threads SET title = ?, title_manual = 1 WHERE account_id = ? AND id = ?",
            (title, db.current_account(), thread_id),
        )


def reset() -> None:
    db.reset()
    index.reset()
    attachments_dir = os.path.join(config.data_path(), "attachments")
    import shutil  # pylint: disable=import-outside-toplevel

    shutil.rmtree(attachments_dir, ignore_errors=True)


def health() -> dict[str, t.Any]:
    ready = False
    detail = None
    try:
        db.read_one("SELECT count(*) FROM items")
        ready = True
    except Exception as err:  # pylint: disable=broad-exception-caught
        detail = str(err)
    return {
        "enabled": config.enabled(),
        "configured": config.configured(),
        "ready": ready,
        "detail": detail,
        "threads": db.read_one("SELECT count(*) FROM threads WHERE account_id = ?", (db.current_account(),))[0] if ready else 0,
        "items": db.read_one("SELECT count(*) FROM items WHERE account_id = ?", (db.current_account(),))[0] if ready else 0,
        "memories": db.read_one("SELECT count(*) FROM memories WHERE account_id = ?", (db.current_account(),))[0] if ready else 0,
    }

def _sections_payload(sections: t.Any, report: t.Any) -> dict[str, t.Any]:
    if isinstance(sections, dict) and ("texts" in sections or "think" in sections):
        return {"texts": sections.get("texts") or {}, "think": sections.get("think") or {}, "report": report}
    return {"texts": sections or {}, "think": {}, "report": report}


def _delete_run(run_id: str) -> None:
    account = db.current_account()
    rows = db.read("SELECT id FROM items WHERE account_id = ? AND run_id = ?", (account, run_id))
    item_ids = [str(row["id"]) for row in rows]
    with db.write_tx() as conn:
        conn.execute("DELETE FROM run_events WHERE account_id = ? AND run_id = ?", (account, run_id))
        conn.execute("DELETE FROM runs WHERE account_id = ? AND id = ?", (account, run_id))
        conn.execute("DELETE FROM citations WHERE account_id = ? AND run_id = ?", (account, run_id))
        conn.execute("DELETE FROM items WHERE account_id = ? AND run_id = ?", (account, run_id))
        conn.execute("DELETE FROM attachments WHERE account_id = ? AND run_id = ?", (account, run_id))
        conn.execute("DELETE FROM run_resume WHERE account_id = ? AND run_id = ?", (db.current_account(), run_id))
    try:
        index.delete_items(db.current_account(), item_ids)
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def run_events(run_id: str = "", thread_id: str = "") -> list[dict[str, t.Any]]:
    if run_id:
        rows = db.read(
            "SELECT run_id, seq, payload_json, at FROM run_events WHERE account_id = ? AND run_id = ? ORDER BY seq",
            (db.current_account(), run_id),
        )
    elif thread_id:
        rows = db.read(
            """SELECT e.run_id, e.seq, e.payload_json, e.at FROM run_events e
               JOIN runs r ON r.id = e.run_id WHERE e.account_id = ? AND r.thread_id = ?
               ORDER BY e.at, e.run_id, e.seq""",
            (db.current_account(), thread_id),
        )
    else:
        return []
    return [
        {
            "runId": str(row["run_id"]),
            "n": int(row["seq"]),
            "data": _parse_json(row["payload_json"], {}),
            "occurredAt": float(row["at"] or 0),
        }
        for row in rows
    ]


# ------------------------------------------------------------ memory CRUD


def update_memory(memory_id: str, content: str) -> None:
    body = (content or "").strip()[:300]
    if not body or not memory_id:
        return
    at = _now_ms()
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE memories SET body=?, search_text=?, updated=?, last_seen=? WHERE account_id=? AND id=?",
            (body, text.segment_keywords(body), at, at, db.current_account(), memory_id),
        )
    row = db.read_one("SELECT * FROM memories WHERE id = ?", (memory_id,))
    if row:
        _index_memory(row)


def forget_memory(memory_id: str) -> None:
    with db.write_tx() as conn:
        conn.execute("DELETE FROM memories WHERE account_id = ? AND id = ?", (db.current_account(), memory_id))
    try:
        index.delete_memories(db.current_account(), [memory_id])
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def reinforce_memory(memory_id: str) -> None:
    at = _now_ms()
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE memories SET strength = strength + 1, last_seen = ?, updated = ? WHERE account_id = ? AND id = ?",
            (at, at, db.current_account(), memory_id),
        )


def set_memory_state(memory_id: str, state: str) -> None:
    at = _now_ms()
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE memories SET state = ?, updated = ? WHERE account_id = ? AND id = ?",
            (state, at, db.current_account(), memory_id),
        )


# --------------------------------------------------------------- templates


def save_template(payload: dict[str, t.Any]) -> dict[str, t.Any] | None:
    name = str(payload.get("name") or payload.get("title") or "").strip()[:160]
    sections = payload.get("sections")
    shape = str(payload.get("shape") or "report")
    if not name or not isinstance(sections, list) or len(sections) < 2:
        return None
    template_id = str(payload.get("id") or "")
    if not template_id.startswith("user-"):
        template_id = f"tpl:{os.urandom(8).hex()}"
    at = _now_ms()
    body = json.dumps({"shape": shape, "sections": sections}, ensure_ascii=False)
    with db.write_tx() as conn:
        conn.execute(
            """INSERT INTO items (account_id, id, kind, title, body, head, search_text, tags_json, meta_json, status, created, updated)
               VALUES (?, ?, 'template', ?, ?, '', ?, '[]', '{}', 'done', ?, ?)
               ON CONFLICT (account_id, id) DO UPDATE SET title=excluded.title, body=excluded.body,
                 search_text=excluded.search_text, updated=excluded.updated""",
            (db.current_account(), template_id, name, body, text.segment_keywords(name), at, at),
        )
    return {"id": template_id, "name": name, "shape": shape, "sections": sections}


def delete_template(template_id: str) -> None:
    with db.write_tx() as conn:
        conn.execute(
            "DELETE FROM items WHERE account_id = ? AND id = ? AND kind = 'template'",
            (db.current_account(), template_id),
        )


# ------------------------------------------------------------------ events


def append_events(run_id: str, events: list[dict[str, t.Any]]) -> None:
    if not run_id or not events:
        return
    with db.write_tx() as conn:
        for event in events:
            seq = int(event.get("n") or 0)
            if seq <= 0:
                continue
            conn.execute(
                "INSERT OR IGNORE INTO run_events (account_id, run_id, seq, payload_json, at) VALUES (?, ?, ?, ?, ?)",
                (db.current_account(), run_id, seq, json.dumps(event.get("data") or {}, ensure_ascii=False), float(event.get("occurredAt") or _now_ms())),
            )


# ------------------------------------------------------------- attachments


def _attachment_bytes(data: str) -> bytes:
    import base64  # pylint: disable=import-outside-toplevel

    if data.startswith("data:"):
        _, _, payload = data.partition(",")
        try:
            return base64.b64decode(payload)
        except Exception:  # pylint: disable=broad-exception-caught
            return payload.encode("utf-8", "replace")
    return data.encode("utf-8", "replace")


def save_attachments(thread_id: str, run_id: str, items: list[dict[str, t.Any]]) -> None:
    if not thread_id or not run_id:
        return
    base = os.path.join(config.data_path(), "attachments")
    os.makedirs(base, exist_ok=True)
    at = _now_ms()
    with db.write_tx() as conn:
        for position, item in enumerate(items):
            attachment_id = f"{run_id}:a{position + 1}"
            path = os.path.join(base, attachment_id.replace(":", "_"))
            raw = _attachment_bytes(str(item.get("data") or ""))
            with open(path, "wb") as handle:
                handle.write(raw)
            conn.execute(
                """INSERT INTO attachments (account_id, id, run_id, thread_id, kind, mime, name, bytes, storage_path, created)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (account_id, id) DO UPDATE SET kind=excluded.kind, mime=excluded.mime, name=excluded.name,
                     bytes=excluded.bytes, storage_path=excluded.storage_path""",
                (
                    db.current_account(),
                    attachment_id,
                    run_id,
                    thread_id,
                    str(item.get("kind") or "file"),
                    str(item.get("mime") or "application/octet-stream"),
                    str(item.get("name") or ""),
                    len(raw),
                    path,
                    at,
                ),
            )


def load_attachments(thread_id: str) -> dict[str, list[dict[str, t.Any]]]:
    rows = db.read(
        "SELECT * FROM attachments WHERE account_id = ? AND thread_id = ? ORDER BY created",
        (db.current_account(), thread_id),
    )
    grouped: dict[str, list[dict[str, t.Any]]] = {}
    for row in rows:
        path = str(row["storage_path"] or "")
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
        except OSError:
            continue
        kind = str(row["kind"] or "file")
        if kind == "file":
            try:
                data = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
        else:
            data = f"data:{row['mime']};base64," + __import__("base64").b64encode(raw).decode("ascii")
        grouped.setdefault(str(row["run_id"]), []).append(
            {"kind": kind, "mime": str(row["mime"] or ""), "name": str(row["name"] or ""), "bytes": int(row["bytes"] or 0), "data": data}
        )
    return grouped


# --------------------------------------------------------------- run resume


def save_resume(run_id: str, thread_id: str, resume_key: str | None = None, context: t.Any = None) -> None:
    if not run_id:
        return
    at = _now_ms()
    with db.write_tx() as conn:
        conn.execute(
            """INSERT INTO run_resume (account_id, run_id, thread_id, resume_key, context_json, updated)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT (account_id, run_id) DO UPDATE SET
                 resume_key = COALESCE(excluded.resume_key, run_resume.resume_key),
                 context_json = COALESCE(excluded.context_json, run_resume.context_json),
                 updated = excluded.updated""",
            (
                db.current_account(),
                run_id,
                thread_id or "",
                resume_key,
                json.dumps(context, ensure_ascii=False) if context is not None else None,
                at,
            ),
        )


def load_resume(run_id: str) -> dict[str, t.Any] | None:
    row = db.read_one("SELECT * FROM run_resume WHERE account_id = ? AND run_id = ?", (db.current_account(), run_id))
    if row is None:
        return None
    return {"resumeKey": row["resume_key"], "context": _parse_json(row["context_json"], None)}


def delete_run_data(run_id: str) -> None:
    _delete_run(run_id)


def clear_resume(run_id: str) -> None:
    with db.write_tx() as conn:
        conn.execute("DELETE FROM run_resume WHERE account_id = ? AND run_id = ?", (db.current_account(), run_id))


def export_snapshot() -> dict[str, t.Any]:
    """The library's portable dump (the client downloads it verbatim)."""
    return {
        "version": 2,
        "exportedAt": _now_ms(),
        "threads": [dict(row) for row in db.read("SELECT * FROM threads WHERE account_id = ? ORDER BY updated DESC", (db.current_account(),))],
        "runs": [dict(row) for row in db.read("SELECT * FROM runs WHERE account_id = ? ORDER BY settled_at DESC", (db.current_account(),))],
        "items": [dict(row) for row in db.read("SELECT * FROM items WHERE account_id = ? ORDER BY updated DESC", (db.current_account(),))],
        "citations": [dict(row) for row in db.read("SELECT * FROM citations WHERE account_id = ?", (db.current_account(),))],
        "memories": [dict(row) for row in db.read("SELECT * FROM memories WHERE account_id = ? ORDER BY last_seen DESC", (db.current_account(),))],
    }


# ------------------------------------------------------- embedding backfill

_EMBED_LOCK = threading.Lock()
_EMBED_RUNNING = False


def kick_embedding() -> None:
    """Fire-and-forget: the write paths call this after a commit; one
    daemon worker drains the pending rows (single-flight, server-side)."""
    global _EMBED_RUNNING
    with _EMBED_LOCK:
        if _EMBED_RUNNING:
            return
        _EMBED_RUNNING = True
    thread = threading.Thread(target=_embed_worker, name="zjs-kb-embed", daemon=True)
    thread.start()


def _embed_worker() -> None:
    global _EMBED_RUNNING
    try:
        account = db.current_account()
        while True:
            rows = db.read(
                """SELECT * FROM items WHERE account_id = ? AND embed_model IS NULL
                   AND kind IN ('source','document') AND (title <> '' OR head <> '')
                   LIMIT 16""",
                (account,),
            )
            if not rows or not embed_service.enabled() or not embed_service.configured():
                break
            texts = [f"{row['title'] or ''}\n{row['head'] or ''}".strip()[:4000] for row in rows]
            try:
                result = embed_service.run_batch(texts, timeout=60.0)
            except Exception as err:  # pylint: disable=broad-exception-caught
                logger.warning("zjsearch knowledge: embedding backfill failed: %s", err)
                break
            if not result:
                break
            vectors, model, usage = result
            if len(vectors) != len(rows):
                break
            docs = [
                {
                    "account_id": account,
                    "id": row["id"],
                    "kind": row["kind"],
                    "thread_id": row["thread_id"] or "",
                    "run_id": row["run_id"] or "",
                    "updated": int(row["updated"] or 0),
                    "text": f"{row['title'] or ''}\n{row['head'] or ''}".strip()[:8000],
                    "vector": list(vector),
                }
                for row, vector in zip(rows, vectors)
            ]
            try:
                index.upsert_items(docs)
            except Exception as err:  # pylint: disable=broad-exception-caught
                logger.warning("zjsearch knowledge: the embed index batch failed: %s", err)
            with db.write_tx() as conn:
                conn.executemany(
                    "UPDATE items SET embed_model = ? WHERE account_id = ? AND id = ?",
                    [(model, account, row["id"]) for row in rows],
                )
            _record_usage("embed", model, usage)
        while True:
            rows = db.read(
                """SELECT * FROM memories WHERE account_id = ? AND embed_model IS NULL
                   AND body <> '' LIMIT 16""",
                (account,),
            )
            if not rows or not embed_service.enabled() or not embed_service.configured():
                break
            texts = [str(row["body"] or "")[:4000] for row in rows]
            try:
                result = embed_service.run_batch(texts, timeout=60.0)
            except Exception as err:  # pylint: disable=broad-exception-caught
                logger.warning("zjsearch knowledge: memory embedding failed: %s", err)
                break
            if not result:
                break
            vectors, model, usage = result
            if len(vectors) != len(rows):
                break
            mem_docs = [
                {
                    "account_id": account,
                    "id": row["id"],
                    "kind": row["kind"],
                    "state": row["state"],
                    "text": str(row["body"] or "")[:8000],
                    "vector": list(vector),
                }
                for row, vector in zip(rows, vectors)
            ]
            try:
                index.upsert_memories(mem_docs)
            except Exception as err:  # pylint: disable=broad-exception-caught
                logger.warning("zjsearch knowledge: the memory embed batch failed: %s", err)
            with db.write_tx() as conn:
                conn.executemany(
                    "UPDATE memories SET embed_model = ? WHERE account_id = ? AND id = ?",
                    [(model, account, row["id"]) for row in rows],
                )
            _record_usage("embed", model, usage)
    finally:
        with _EMBED_LOCK:
            _EMBED_RUNNING = False


def list_thread_tags() -> dict[str, list[str]]:
    """Per-thread concept tags: the run's own tags plus its thread-bound
    items' tags (the directory's tag chips)."""
    account = db.current_account()
    found: dict[str, list[str]] = {}
    for row in db.read(
        "SELECT thread_id, tags_json FROM runs WHERE account_id = ? AND tags_json <> '[]'", (account,)
    ):
        if row["thread_id"]:
            found.setdefault(str(row["thread_id"]), []).extend(_parse_json(row["tags_json"], []))
    for row in db.read(
        "SELECT thread_id, tags_json FROM items WHERE account_id = ? AND thread_id IS NOT NULL AND tags_json <> '[]'",
        (account,),
    ):
        found.setdefault(str(row["thread_id"]), []).extend(_parse_json(row["tags_json"], []))
    return {key: sorted({str(tag) for tag in value if str(tag)}) for key, value in found.items()}


def episodes(query: str, limit: int = 6) -> list[dict[str, t.Any]]:
    """The related-episodes read: recent threads, cross-encoder ordered
    when a query rides along."""
    rows = list_threads(24)
    query = (query or "").strip()
    if query and len(rows) >= 2 and rerank_service.enabled() and rerank_service.configured():
        docs = [f"{row['title']} — {row['preview'][:200]}" for row in rows]
        try:
            outcome = rerank_service.rerank(query, docs)
        except Exception:  # pylint: disable=broad-exception-caught
            outcome = None
        if outcome:
            order, tokens = outcome
            if order and len(order) == len(docs):
                rows = [rows[index] for index in order if index < len(rows)]
                _record_usage(
                    "rerank", None, {"input": int(tokens or 0)} if not isinstance(tokens, dict) else tokens
                )
    return rows[:limit]
