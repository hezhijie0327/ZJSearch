# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The store's read layer: directory listings, the hybrid retrieval
(recall/search), the stats/graph/inspector views and the resume/export
reads.  Everything here is side-effect free.
"""

import json
import logging
import os
import threading
import time
import typing as t

from searx.zjsearch.ai.llm import embed as embed_service
from searx.zjsearch.ai.llm import rerank as rerank_service
from searx.zjsearch.store import config
from searx.zjsearch.store.core import db, index, text
from searx.zjsearch.store.core.rows import (
    _ITEM_SELECT,
    _item_json,
    _memories_by_ids,
    _memory_json,
    _parse_json,
    _rows_by_ids,
    _run_json,
    _sections_payload,
    _thread_json,
    now_ms,
)

from searx.zjsearch.store.services.writes import record_usage

logger = logging.getLogger(__name__)

RRF_K = 60
SEARCH_KINDS = ["source", "document", "call", "task", "clarify"]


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
    record_usage("embed", model, usage)
    return list(vectors[0])


def _rrf(score_map: dict[str, float], ids: list[str], weight: float) -> None:
    for rank, item_id in enumerate(ids):
        score_map[item_id] = score_map.get(item_id, 0.0) + weight / (RRF_K + rank + 1)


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
    record_usage("rerank", None, {"input": int(tokens or 0)} if not isinstance(tokens, dict) else tokens)
    head = rows[:16]
    reranked = [head[index] for index in order if index < len(head)]
    return reranked + rows[16:]


def list_threads(limit: int = 40, offset: int = 0) -> list[dict[str, t.Any]]:
    sweep_stale_runs()
    rows = db.read(
        """\
SELECT h.id, h.title, h.preview, h.updated,
  (SELECT count(*) FROM runs r
     WHERE r.account_id = h.account_id AND r.thread_id = h.id) AS runs,
  (SELECT count(DISTINCT c.source_id) FROM citations c
     WHERE c.account_id = h.account_id AND c.thread_id = h.id) AS sources,
  (SELECT count(*) FROM runs r
     WHERE r.account_id = h.account_id AND r.thread_id = h.id AND r.status = 'done'
       AND json_extract(r.sections_json, '$.report') IS NOT NULL) AS reports,
  (SELECT r.status FROM runs r
     WHERE r.account_id = h.account_id AND r.thread_id = h.id
     ORDER BY r.run_no DESC LIMIT 1) AS status,
  (SELECT CASE WHEN r.answer <> '' THEN 1 ELSE 0 END FROM runs r
     WHERE r.account_id = h.account_id AND r.thread_id = h.id
     ORDER BY r.run_no DESC LIMIT 1) AS answered,
  EXISTS (SELECT 1 FROM schedule_runs sr
     WHERE sr.account_id = h.account_id AND sr.thread_id = h.id) AS scheduled
FROM threads h WHERE h.account_id = ? ORDER BY h.updated DESC LIMIT ? OFFSET ?""",
        (db.current_account(), limit, offset),
    )
    modes: dict[str, list[str]] = {}
    for row in db.read("SELECT thread_id, mode FROM runs WHERE account_id = ? AND mode <> ''", (db.current_account(),)):
        modes.setdefault(str(row["thread_id"]), []).append(str(row["mode"]))
    # the SUB-RESEARCH summaries (every follow-up run's question): the
    # thread row's expandable "sub-topics" -- run 1 is the main research
    # the row itself names, runs 2+ ride as the children
    topics: dict[str, list[dict[str, t.Any]]] = {}
    for row in db.read(
        "SELECT thread_id, run_no, q, status, started_at FROM runs WHERE account_id = ? AND run_no > 1"
        " ORDER BY thread_id, run_no",
        (db.current_account(),),
    ):
        topics.setdefault(str(row["thread_id"]), []).append(
            {
                "n": int(row["run_no"] or 0),
                "q": str(row["q"] or "").strip()[:120],
                "status": str(row["status"] or ""),
                "at": float(row["started_at"] or 0),
            }
        )
    return [
        _thread_json(row, sorted(set(modes.get(str(row["id"]), []))), topics=topics.get(str(row["id"]))) for row in rows
    ]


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
    if kind == "run":
        rows = db.read(
            """SELECT * FROM runs WHERE account_id = ?
               ORDER BY COALESCE(settled_at, started_at) DESC LIMIT ?""",
            (db.current_account(), limit),
        )
        return [_run_json(row) for row in rows]
    rows = db.read(
        _ITEM_SELECT + " WHERE i.account_id = ? AND i.kind = ? ORDER BY i.updated DESC LIMIT ?",
        (db.current_account(), kind, limit),
    )
    return [_item_json(row) for row in rows]


def items_by_tag(tag: str, limit: int = 20) -> list[dict[str, t.Any]]:
    rows = db.read(
        _ITEM_SELECT + """ WHERE i.account_id = ? AND i.kind IN ('source','document')
              AND EXISTS (SELECT 1 FROM json_each(i.tags_json) WHERE json_each.value = ?)
              ORDER BY i.updated DESC LIMIT ?""",
        (db.current_account(), tag, limit),
    )
    result = [_item_json(row) for row in rows]
    run_rows = db.read(
        """SELECT * FROM runs WHERE account_id = ?
             AND EXISTS (SELECT 1 FROM json_each(tags_json) WHERE json_each.value = ?)
           ORDER BY COALESCE(settled_at, started_at) DESC LIMIT ?""",
        (db.current_account(), tag, limit),
    )
    result.extend(_run_json(row) for row in run_rows)
    result.sort(key=lambda row: row["updated"], reverse=True)
    return result[:limit]


def list_memories(limit: int = 40) -> list[dict[str, t.Any]]:
    rows = db.read(
        "SELECT * FROM memories WHERE account_id = ? ORDER BY last_seen DESC, strength DESC LIMIT ?",
        (db.current_account(), limit),
    )
    return [_memory_json(row) for row in rows]


def templates() -> list[dict[str, t.Any]]:
    rows = db.read(
        "SELECT * FROM items WHERE account_id = ? AND kind='template' ORDER BY created", (db.current_account(),)
    )
    result: list[dict[str, t.Any]] = []
    for row in rows:
        body = _parse_json(row["body"], None)
        if isinstance(body, dict) and isinstance(body.get("sections"), list):
            result.append({**body, "id": row["id"], "name": row["title"]})
        elif isinstance(body, list) and len(body) >= 2:
            result.append({"id": row["id"], "name": row["title"], "shape": "report", "sections": body})
    return result


def stats(account: str | None = None) -> dict[str, t.Any]:
    owner = account or db.current_account()

    def scalar(sql: str, params: tuple = ()) -> int:
        params = (owner, *params)
        row = db.read_one(sql, params)
        return int(row[0] or 0) if row else 0

    usage: dict[str, t.Any] = {"input": 0, "output": 0, "thoughts": 0, "cached": 0, "cache_write": 0}
    has_usage = False

    def fold_bucket(kind: str, report: dict[str, t.Any], model: str = "") -> None:
        """One SIDE-model bucket into the usage document: calls plus the
        numeric fields the class reports (tokens for the input-only models,
        input/output for the LLM gates).  The TOP-LEVEL input/output stay
        the main model's -- folding a side bucket's tokens there would read
        as LLM prompt spend."""
        bucket = usage.setdefault(kind, {"calls": 0, "input": 0, "output": 0, "tokens": 0, "model": ""})
        for field in ("calls", "input", "output", "tokens"):
            try:
                bucket[field] = int(bucket.get(field) or 0) + int(report.get(field) or 0)
            except (TypeError, ValueError):
                continue
        if model:
            bucket["model"] = model

    for row in db.read(
        "SELECT usage_json FROM runs WHERE account_id = ? AND usage_json IS NOT NULL",
        (owner,),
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
        # the settle's own side-model buckets (rerank / decision / embedding
        # / gates) ride the SAME usage document -- the client's tiles read
        # them per kind
        for key, value in parsed.items():
            if isinstance(value, dict):
                fold_bucket(str(key), value)
    usage_rows = db.read(
        """SELECT kind, count(*) AS calls, COALESCE(sum(input_tokens),0) AS input,
                  COALESCE(sum(output_tokens),0) AS output, max(model) AS model
           FROM usage_events WHERE account_id = ? GROUP BY kind""",
        (owner,),
    )
    for row in usage_rows:
        # the events lane names the embedding class `embed`; the settle
        # bucket is `embedding` -- ONE key for the client
        kind = "embedding" if str(row["kind"]) == "embed" else str(row["kind"])
        has_usage = True
        fold_bucket(
            kind,
            {
                "calls": row["calls"],
                "input": row["input"],
                "output": row["output"],
                "tokens": int(row["input"] or 0) + int(row["output"] or 0),
            },
            str(row["model"] or ""),
        )
    usage = usage if has_usage else None
    model_row = db.read_one(
        "SELECT embed_model FROM items WHERE account_id = ? AND embed_model IS NOT NULL LIMIT 1",
        (owner,),
    )
    return {
        "threads": scalar("SELECT count(*) FROM threads WHERE account_id = ?"),
        "runs": scalar("SELECT count(*) FROM runs WHERE account_id = ?"),
        "sources": scalar("SELECT count(*) FROM items WHERE account_id = ? AND kind='source'"),
        "documents": scalar("SELECT count(*) FROM items WHERE account_id = ? AND kind='document'"),
        "memories": scalar("SELECT count(*) FROM memories WHERE account_id = ?"),
        "answers": scalar("SELECT count(*) FROM runs WHERE account_id = ? AND answer <> ''"),
        "events": scalar("SELECT count(*) FROM run_events WHERE account_id = ?"),
        "approxBytes": scalar("SELECT COALESCE(sum(length(body)),0) FROM items WHERE account_id = ?"),
        "embedModel": model_row[0] if model_row else None,
        "usage": usage,
    }


def graph(limit: int = 40) -> dict[str, t.Any]:
    # the graph's vocabulary is the union of item tags AND the settled
    # runs' own concept tags: runs live in their own table, but their tags
    # are the semantic layer the extractor produces
    rows = db.read(
        """SELECT tag, sum(uses) AS uses FROM (
  SELECT json_each.value AS tag, count(*) AS uses
    FROM items, json_each(items.tags_json)
   WHERE items.account_id = ? AND items.kind IN ('source','document') AND items.tags_json <> '[]'
   GROUP BY json_each.value
  UNION ALL
  SELECT json_each.value AS tag, count(*) AS uses
    FROM runs, json_each(runs.tags_json)
   WHERE runs.account_id = ? AND runs.tags_json <> '[]'
   GROUP BY json_each.value
) GROUP BY tag ORDER BY uses DESC LIMIT ?""",
        (db.current_account(), db.current_account(), limit),
    )
    nodes = [{"tag": str(row["tag"]), "uses": int(row["uses"])} for row in rows]
    names = {node["tag"] for node in nodes}
    pairs: dict[tuple[str, str], int] = {}
    tag_lists = [
        _parse_json(row["tags_json"], [])
        for row in db.read(
            "SELECT tags_json FROM items WHERE account_id = ? AND kind IN ('source','document')",
            (db.current_account(),),
        )
    ] + [
        _parse_json(row["tags_json"], [])
        for row in db.read("SELECT tags_json FROM runs WHERE account_id = ?", (db.current_account(),))
    ]
    for raw_tags in tag_lists:
        tags = sorted({str(tag) for tag in raw_tags if str(tag) in names})
        for left in range(len(tags)):
            for right in range(left + 1, len(tags)):
                key = (tags[left], tags[right])
                pairs[key] = pairs.get(key, 0) + 1
    edges = [
        {"a": left, "b": right, "w": weight}
        for (left, right), weight in sorted(pairs.items(), key=lambda item: item[1], reverse=True)[:160]
    ]
    return {"nodes": nodes, "edges": edges}


_SOURCE_CARD_META_KEYS = (
    "score",
    "engines",
    "img",
    "category",
    "template",
    "published_date",
    "metadata",
    "author",
    "views",
    "length_display",
    "length_seconds",
    "crawled",
)


def _source_meta_extras(meta_json: t.Any) -> dict[str, t.Any]:
    """Source-card fields (score / engines / thumbnail / dates) persisted in
    the source row's meta so inspector and thread source lists render the same
    card attribution as a live run."""
    meta = _parse_json(meta_json, {})
    if not isinstance(meta, dict):
        return {}
    out: dict[str, t.Any] = {}
    for key in _SOURCE_CARD_META_KEYS:
        value = meta.get(key)
        if value is not None and value != "" and value != []:
            out[key] = value
    return out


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
FROM citations c JOIN items i ON i.account_id = c.account_id AND i.id = c.source_id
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
        "status": str(latest["status"] or "") if latest else "",
        "answered": run is not None,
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
                **_source_meta_extras(row["meta_json"]),
            }
            for row in source_rows
        ],
    }


def item_body(item_id: str) -> str:
    row = db.read_one("SELECT body FROM items WHERE account_id = ? AND id = ?", (db.current_account(), item_id))
    return str(row["body"] or "") if row else ""


# -------------------------------------------------------------- retrieval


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
    merged: list[tuple[str, float, str]] = [(item_id, score, "item") for item_id, score in scores.items()] + [
        (item_id, score, "memory") for item_id, score in memory_scores.items()
    ]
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
                    "meta": {
                        "mkind": row["kind"],
                        "origin": row["origin"],
                        "state": row["state"],
                        "strength": row["strength"],
                    },
                }
            )
    if rerank and len(result) >= 2 and rerank_service.enabled() and rerank_service.configured():
        result = _rerank(query, result)
    return result


def search(query: str, limit: int = 24, kinds: list[str] | None = None) -> list[dict[str, t.Any]]:
    return recall(query, kinds or SEARCH_KINDS, limit, rerank=False)


def recall_entries(kind: str, query: str, limit: int = 12) -> list[dict[str, str]]:
    """The run's LIVE recall answer, served in-process (the wire round trip
    through the browser is gone): ``memory`` returns the active memory rows
    the model's own query matches, everything else the hybrid page/source
    rows in the handler's entry shape."""
    if kind == "memory":
        needle = (query or "").strip().lower()
        rows = db.read(
            """SELECT * FROM memories WHERE account_id = ? AND state = 'active'
               ORDER BY strength DESC, last_seen DESC LIMIT 200""",
            (db.current_account(),),
        )
        entries: list[dict[str, str]] = []
        for row in rows:
            content = str(row["body"] or "")
            if needle and needle not in content.lower():
                continue
            entries.append(
                {
                    "id": str(row["id"]),
                    "kind": str(row["kind"] or "fact"),
                    "content": content,
                    "host": str(row["host"] or ""),
                }
            )
            if len(entries) >= limit:
                break
        return entries
    query = (query or "").strip()
    if not query:
        return []
    entries = []
    for item in recall(query, ["document"], 4, rerank=False):
        entries.append({"url": "", "title": item["title"], "text": str(item["body"] or "")[:1500]})
    for item in recall(query, ["source"], 6, rerank=False):
        entries.append(
            {
                "url": str(item["url"] or ""),
                "title": item["title"],
                "host": str(item["host"] or ""),
                "text": "",
            }
        )
    return entries


# --------------------------------------------------------------- writes


def run_events(run_id: str = "", thread_id: str = "") -> list[dict[str, t.Any]]:
    if run_id:
        rows = db.read(
            "SELECT run_id, seq, payload_json, at FROM run_events WHERE account_id = ? AND run_id = ? ORDER BY seq",
            (db.current_account(), run_id),
        )
    elif thread_id:
        rows = db.read(
            """SELECT e.run_id, e.seq, e.payload_json, e.at FROM run_events e
               JOIN runs r ON r.account_id = e.account_id AND r.id = e.run_id WHERE e.account_id = ? AND r.thread_id = ?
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
            {
                "kind": kind,
                "mime": str(row["mime"] or ""),
                "name": str(row["name"] or ""),
                "bytes": int(row["bytes"] or 0),
                "data": data,
            }
        )
    return grouped


# --------------------------------------------------------------- run resume


def load_resume_bundle(run_id: str) -> dict[str, t.Any] | None:
    """Resume-by-reference (D5): everything the SERVER needs to rebuild a
    continue payload from the store alone -- the checkpoint envelope (v2:
    messages, the id-space seeds, the subagent registry, the pending
    steers; v1 rows carry the bare message array), the thread's gathered
    sources with their stored [n]s, the interrupted outline and the
    write-phase mark, both off the event log (they survive a run that
    never settled).  ``None`` when the store holds nothing."""
    row = db.read_one("SELECT * FROM run_resume WHERE account_id = ? AND run_id = ?", (db.current_account(), run_id))
    if row is None:
        return None
    context = _parse_json(row["context_json"], None)
    envelope: dict[str, t.Any] = (
        context if isinstance(context, dict) else {"v": 1, "messages": context if isinstance(context, list) else []}
    )
    events = db.read(
        "SELECT seq, payload_json FROM run_events WHERE account_id = ? AND run_id = ? ORDER BY seq DESC LIMIT 200",
        (db.current_account(), run_id),
    )
    entry_base = envelope.get("entry_base") or 0
    round_base = envelope.get("round_base") or 0
    write_direct = False
    outline: dict[str, t.Any] | None = None
    for row_event in events:
        event = _parse_json(row_event["payload_json"], None)
        if not isinstance(event, dict):
            continue
        if isinstance(event.get("entry"), int):
            entry_base = max(entry_base, event["entry"])
        if isinstance(event.get("round"), int):
            round_base = max(round_base, event["round"])
        if not write_direct and event.get("e") == "phase" and event.get("name") == "write":
            write_direct = True
        if outline is None and event.get("e") == "outline" and isinstance(event.get("sections"), list):
            outline = {
                "title": str(event.get("title") or ""),
                "subtitle": str(event.get("subtitle") or ""),
                "template": str(event.get("template") or "").strip()[:80] or None,
                "sections": [
                    {"title": str(section.get("title") or ""), "brief": str(section.get("brief") or "")}
                    for section in event["sections"]
                    if isinstance(section, dict)
                ],
            }
    sources = [
        {"n": int(item["n"] or 0), "url": str(item["url"] or ""), "title": str(item["title"] or "")}
        for item in db.read(
            "SELECT n, url, title FROM items WHERE account_id = ? AND thread_id = ? AND kind = 'source'"
            " AND url IS NOT NULL ORDER BY created",
            (db.current_account(), row["thread_id"]),
        )
    ]
    return {
        "messages": envelope.get("messages") or [],
        "entry_base": entry_base,
        "round_base": round_base,
        "subagents": envelope.get("subagents") or {},
        "steers": envelope.get("steers") or [],
        "sources": sources,
        "outline": outline,
        "write_direct": write_direct,
    }


def export_snapshot() -> dict[str, t.Any]:
    """The library's portable dump (the client downloads it verbatim)."""
    return {
        "version": 2,
        "exportedAt": now_ms(),
        "threads": [
            dict(row)
            for row in db.read(
                "SELECT * FROM threads WHERE account_id = ? ORDER BY updated DESC", (db.current_account(),)
            )
        ],
        "runs": [
            dict(row)
            for row in db.read(
                "SELECT * FROM runs WHERE account_id = ? ORDER BY settled_at DESC", (db.current_account(),)
            )
        ],
        "items": [
            dict(row)
            for row in db.read(
                "SELECT * FROM items WHERE account_id = ? ORDER BY updated DESC", (db.current_account(),)
            )
        ],
        "citations": [
            dict(row) for row in db.read("SELECT * FROM citations WHERE account_id = ?", (db.current_account(),))
        ],
        "memories": [
            dict(row)
            for row in db.read(
                "SELECT * FROM memories WHERE account_id = ? ORDER BY last_seen DESC", (db.current_account(),)
            )
        ],
    }


# ------------------------------------------------------- embedding backfill


def list_thread_tags() -> dict[str, list[str]]:
    """Per-thread concept tags: the run's own tags plus its thread-bound
    items' tags (the directory's tag chips)."""
    account = db.current_account()
    found: dict[str, list[str]] = {}
    for row in db.read("SELECT thread_id, tags_json FROM runs WHERE account_id = ? AND tags_json <> '[]'", (account,)):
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
                record_usage("rerank", None, {"input": int(tokens or 0)} if not isinstance(tokens, dict) else tokens)
    return rows[:limit]


def health() -> dict[str, t.Any]:
    ready = False
    detail = None
    try:
        db.read_one("SELECT count(*) FROM items")
        ready = True
    except Exception as err:  # pylint: disable=broad-exception-caught
        # the raw exception carries the store path / schema internals: the
        # wire detail stays a fixed line, the log keeps the exception
        logger.exception("zjsearch store health check failed: %s", err)
        detail = "store unavailable"
    return {
        "enabled": config.enabled(),
        "configured": config.configured(),
        "ready": ready,
        "detail": detail,
        "threads": (
            db.read_one("SELECT count(*) FROM threads WHERE account_id = ?", (db.current_account(),))[0] if ready else 0
        ),
        "items": (
            db.read_one("SELECT count(*) FROM items WHERE account_id = ?", (db.current_account(),))[0] if ready else 0
        ),
        "memories": (
            db.read_one("SELECT count(*) FROM memories WHERE account_id = ?", (db.current_account(),))[0]
            if ready
            else 0
        ),
    }


_STALE_SWEPT_AT = 0.0
_STALE_RUN_SECONDS = 2 * 60 * 60


def admin_account_usage() -> list[dict[str, t.Any]]:
    """ADMIN: every account's storage footprint through the SAME lens the
    owner sees (one stats() per distinct account), the shared anonymous
    account sorting last -- the admin is the max permission."""
    with db.write_tx() as conn:
        accounts = [str(row[0]) for row in conn.execute("""SELECT DISTINCT account_id FROM threads
                   UNION SELECT DISTINCT account_id FROM items
                   UNION SELECT DISTINCT account_id FROM runs
                   UNION SELECT DISTINCT account_id FROM usage_events""")]
    out = []
    for entry in accounts:
        one = stats(entry)
        one["account"] = entry
        out.append(one)
    out.sort(key=lambda row: (0 if row["account"] != "anonymous" else 1, -row["approxBytes"]))
    return out


def sweep_stale_runs() -> None:
    """A process restart kills in-flight drivers; the store still says
    "streaming".  Correct the lie at most once an hour: runs silent past
    the ceiling settle as errors (their events/answer stay intact)."""
    global _STALE_SWEPT_AT  # pylint: disable=global-statement
    now = now_ms()
    if now - _STALE_SWEPT_AT < 3_600_000:
        return
    _STALE_SWEPT_AT = now
    cutoff = now - _STALE_RUN_SECONDS * 1000
    with db.write_tx() as conn:
        conn.execute(
            """UPDATE runs SET status = 'error', settled_at = ?
               WHERE account_id = ? AND status = 'streaming' AND started_at < ?""",
            (now, db.current_account(), cutoff),
        )


def past_ref_counts(urls: list[str], limit: int = 512) -> dict[str, int]:
    """How many PAST runs cited each url (the source card's cross-session
    badge): one grouped query; the current run has no citations yet."""
    hashes = {text.url_hash(url) for url in urls[:limit] if url}
    if not hashes:
        return {}
    placeholders = ",".join("?" for _ in hashes)
    rows = db.read(
        f"""SELECT i.url AS url, count(DISTINCT c.run_id) AS refs
              FROM citations c JOIN items i
                ON i.account_id = c.account_id AND i.id = c.source_id
             WHERE c.account_id = ? AND i.url_hash IN ({placeholders})
             GROUP BY i.url""",
        [db.current_account(), *hashes],
    )
    return {str(row["url"] or ""): int(row["refs"] or 0) for row in rows}


def stored_run(run_id: str) -> dict[str, t.Any] | None:
    """The run's persisted state, for a CONTINUE attempt's seed: the
    previous answer/sections/tags/plan/sources survive the resumed
    settle instead of flashing empty."""
    account = db.current_account()
    row = db.read_one("SELECT * FROM runs WHERE account_id = ? AND id = ?", (account, run_id))
    if row is None:
        return None
    stored = _parse_json(row["sections_json"], {})
    if not isinstance(stored, dict):
        stored = {}
    report = stored.get("report") if isinstance(stored.get("report"), dict) else None
    sources: list[dict[str, t.Any]] = []
    for source in db.read(
        """SELECT c.n, i.url, i.title, i.host, i.head, i.meta_json
             FROM citations c JOIN items i
               ON i.account_id = c.account_id AND i.id = c.source_id
            WHERE c.account_id = ? AND c.run_id = ? ORDER BY c.n""",
        (account, run_id),
    ):
        sources.append(
            {
                "n": int(source["n"] or 0),
                "url": str(source["url"] or ""),
                "title": str(source["title"] or ""),
                "host": str(source["host"] or ""),
                "content": str(source["head"] or ""),
                "favicon": _parse_json(source["meta_json"], {}).get("favicon", ""),
                **_source_meta_extras(source["meta_json"]),
            }
        )
    task = db.read_one(
        "SELECT meta_json FROM items WHERE account_id = ? AND id = ?",
        (account, f"task:{run_id}"),
    )
    plan = _parse_json(task["meta_json"], {}).get("items", []) if task else []
    tags = _parse_json(row["tags_json"], [])
    return {
        "answer": str(row["answer"] or ""),
        "status": str(row["status"] or ""),
        "sections": stored.get("texts") if isinstance(stored.get("texts"), dict) else {},
        "section_think": stored.get("think") if isinstance(stored.get("think"), dict) else {},
        "report": report,
        "tags": [str(tag) for tag in tags] if isinstance(tags, list) else [],
        "sources": sources,
        "plan": plan if isinstance(plan, list) else [],
    }


def thread_ledger(thread_id: str) -> dict[str, list[str]] | None:
    """The thread's accumulated findings ledger AS THE SERVER SEES IT --
    the mirror of the client fold's own gather over the persisted
    `findings` wire events (each event is a full ledger snapshot; the
    LAST one per run carries the run's final state).  Active facts
    first, then open gaps, ONE dedup across both, the 40/12 caps.  The
    store owns the events, so a fresh tab and a scheduled run see the
    same context the browser tab had.  ``None`` when the thread carries
    no ledger (the caller falls back to the body's legacy field)."""
    rows = db.read(
        """SELECT e.run_id, e.payload_json FROM run_events e
           JOIN runs r ON r.account_id = e.account_id AND r.id = e.run_id
           WHERE e.account_id = ? AND r.thread_id = ? AND e.payload_json LIKE '%"findings"%'
           ORDER BY e.at, e.run_id, e.seq""",
        (db.current_account(), thread_id),
    )
    last_by_run: dict[str, dict[str, t.Any]] = {}
    for row in rows:
        data = _parse_json(str(row["payload_json"]), {})
        if data.get("e") == "findings":
            last_by_run[str(row["run_id"])] = data
    if not last_by_run:
        return None
    seen: set[str] = set()
    facts: list[str] = []
    gaps: list[str] = []
    for data in last_by_run.values():  # insertion order = run order
        for item in data.get("items") or []:
            if item.get("status") != "active":
                continue
            statement = str(item.get("text") or "").strip()
            if statement and statement not in seen:
                seen.add(statement)
                facts.append(statement)
        for gap in data.get("gaps") or []:
            if gap.get("status") != "open":
                continue
            question = str(gap.get("q") or "").strip()
            if question and question not in seen:
                seen.add(question)
                gaps.append(question)
    facts = [fact[:300] for fact in facts[:40]]
    gaps = [gap[:200] for gap in gaps[:12]]
    return {"facts": facts, "gaps": gaps} if facts or gaps else None


def past_context(query: str, source_limit: int = 6, file_limit: int = 4) -> dict[str, t.Any]:
    """The run's pre-flight knowledge context (the old client assembled it
    from the browser store): sources + topics for the outline/history
    lanes, the uploaded file heads and the cross-session ref counts."""
    query = (query or "").strip()
    if not query:
        return {"sources": [], "topics": [], "files": [], "refs": {}}
    sources: list[dict[str, t.Any]] = []
    topics: list[str] = []
    for item in recall(query, ["source"], source_limit, rerank=False):
        if not item.get("url"):
            continue
        sources.append({"url": item["url"], "title": item["title"], "refs": int(item.get("refs") or 0)})
        if item["title"]:
            topics.append(str(item["title"]).strip())
    files: list[dict[str, str]] = []
    for item in recall(query, ["document"], file_limit, rerank=False):
        files.append({"url": "", "title": item["title"], "text": str(item.get("body") or "")[:1500]})
        if item["title"]:
            topics.append(str(item["title"]).strip())
    return {
        "sources": sources,
        "topics": list(dict.fromkeys(topic for topic in topics if topic))[:8],
        "files": files,
        "refs": {row["url"]: row["refs"] for row in sources if row["url"]},
    }
