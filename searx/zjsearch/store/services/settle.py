# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run settle: the authoritative write of a finished run
(runs/items/citations/tags), the late usage/title corrections and the
uploaded documents' searchable rows.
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
    _sections_payload,
    _thread_json,
    now_ms,
)

from searx.zjsearch.store.services.writes import (
    _index_item_with_vector,
    _upsert_item,
    _upsert_thread,
    clear_resume,
    kick_embedding,
)

logger = logging.getLogger(__name__)

def settle_run(payload: dict[str, t.Any]) -> None:
    thread_id = str(payload.get("threadId") or "")
    run_no = int(payload.get("runNo") or 0)
    if not thread_id or run_no <= 0:
        return
    run_id = f"{thread_id}:{run_no}"
    q = str(payload.get("q") or "")
    answer = str(payload.get("answer") or "")
    at = float(payload.get("settledAt") or now_ms())
    started = float(payload.get("startedAt") or at)
    tags = text.unique_tags([*(payload.get("tags") or [])])
    sources = payload.get("sources") or []
    plan = payload.get("plan") or []
    clarify = str(payload.get("clarify") or "")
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
                 mode=excluded.mode, model=excluded.model, started_at=excluded.started_at,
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
        # the late title pass owns the thread title; a re-settle must not
        # put the question prefix back over it.  An empty answer keeps the
        # existing preview.
        _upsert_thread(
            conn,
            thread_id,
            title=None,
            preview=answer[:400] if answer else None,
            manual=False,
            at=at,
        )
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
            source_meta: dict[str, t.Any] = {"favicon": source.get("favicon") or ""}
            for meta_key in (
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
            ):
                meta_value = source.get(meta_key)
                if meta_value is not None and meta_value != "" and meta_value != []:
                    source_meta[meta_key] = meta_value
            if source.get("crawled"):
                source_meta["crawled"] = True
            _upsert_item(
                conn,
                {
                    "id": source_id,
                    "kind": "source",
                    "url": url,
                    "url_hash": url_hash,
                    "host": str(source.get("host") or source.get("netloc") or ""),
                    "title": str(source.get("title") or "")[:300],
                    "body": str(source.get("content") or source.get("snippet") or "")[: config.max_body_chars()],
                    "meta": source_meta,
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
                    "SELECT tags_json, meta_json FROM items WHERE account_id = ? AND id = ?",
                    (db.current_account(), source_id),
                ).fetchone()
                if item_row is None:
                    continue
                merged = text.unique_tags([*_parse_json(item_row["tags_json"], []), *finding_tags])
                meta = _parse_json(item_row["meta_json"], {})
                if not isinstance(meta, dict):
                    meta = {}
                # a fresh finding tag set must get the normalization pass too
                meta.pop("tnormed", None)
                conn.execute(
                    "UPDATE items SET tags_json = ?, meta_json = ? WHERE account_id = ? AND id = ?",
                    (
                        json.dumps(merged, ensure_ascii=False),
                        json.dumps(meta, ensure_ascii=False),
                        db.current_account(),
                        source_id,
                    ),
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
    if str(payload.get("status") or "done") == "done":
        # a completed run cannot be continued; its transcript checkpoint
        # is dead weight (a stopped/error run keeps it for the continue lane)
        clear_resume(run_id)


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


def run_status(run_id: str) -> str | None:
    row = db.read_one("SELECT status FROM runs WHERE account_id = ? AND id = ?", (db.current_account(), run_id))
    return str(row["status"]) if row else None


def next_event_seq(run_id: str) -> int:
    row = db.read_one(
        "SELECT COALESCE(max(seq), 0) FROM run_events WHERE account_id = ? AND run_id = ?",
        (db.current_account(), run_id),
    )
    return int(row[0] or 0) if row else 0


def reset_run_attempt(run_id: str) -> None:
    """A retry on the same run id drops the dead attempt's run-scoped rows
    (citations, call/task/clarify items); the canonical sources stay, the
    event log keeps its history and gains the retry marker."""
    account = db.current_account()
    with db.write_tx() as conn:
        conn.execute("DELETE FROM citations WHERE account_id = ? AND run_id = ?", (account, run_id))
        conn.execute(
            "DELETE FROM items WHERE account_id = ? AND run_id = ? AND kind IN ('call','task','clarify')",
            (account, run_id),
        )


def update_run_usage(run_id: str, usage: t.Any) -> None:
    if not isinstance(usage, dict):
        return
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE runs SET usage_json = ? WHERE account_id = ? AND id = ?",
            (json.dumps(usage, ensure_ascii=False), db.current_account(), run_id),
        )


def apply_run_title(thread_id: str, title: str, run_no: int | None = None) -> None:
    """The late title pass: the thread's display title.  FIRST GENERATED
    TITLE WINS -- the pass runs per run, but the thread is named by the
    first question's GENERATED title (the list row would otherwise rename
    itself on every follow-up).  The ONLY overridable title is the
    mechanical fallback -- the bare first question a thread is born with
    before any generation landed: a generated title always replaces it,
    so run 1's failed pass is healed by run 2's (and the fallback keeps
    the row honest meanwhile).  A manual rename outranks every pass; a
    SUPERSEDED run's late tail never titles at all."""
    title = (title or "").strip()[:160]
    if not thread_id or not title:
        return
    latest = db.read_one(
        "SELECT max(run_no) FROM runs WHERE account_id = ? AND thread_id = ?",
        (db.current_account(), thread_id),
    )
    if run_no is not None and latest is not None and int(latest[0] or 0) > int(run_no):
        return
    existing = db.read_one(
        "SELECT title, title_manual FROM threads WHERE account_id = ? AND id = ?",
        (db.current_account(), thread_id),
    )
    if existing is not None and int(existing["title_manual"] or 0):
        return
    current = str(existing["title"] if existing is not None else "") or ""
    if current.strip():
        first = db.read_one(
            "SELECT q FROM runs WHERE account_id = ? AND thread_id = ? ORDER BY run_no LIMIT 1",
            (db.current_account(), thread_id),
        )
        fallback = str((first[0] if first else "") or "")[:160]
        if current != fallback and current != fallback.strip():
            return
    with db.write_tx() as conn:
        _upsert_thread(conn, thread_id, title=title, preview=None, manual=False, at=now_ms())


def archive_attachment_documents(thread_id: str, run_id: str, items: list[dict[str, t.Any]]) -> None:
    """The upload's extracted markdown becomes SEARCHABLE rows (the
    attachment table alone keeps the opaque bytes): one kind='document' row
    per file, url-less so recall_history treats it as user material."""
    at = now_ms()
    indexed: list[str] = []
    with db.write_tx() as conn:
        for position, item in enumerate(items):
            body = str(item.get("text") or "").strip()
            if not body:
                continue
            name = str(item.get("name") or "attachment")[:300]
            doc_id = f"doc:{text.url_hash(f'{run_id}:{position}:{name}')}"
            _upsert_item(
                conn,
                {
                    "id": doc_id,
                    "kind": "document",
                    "thread_id": thread_id,
                    "run_id": run_id,
                    "title": name,
                    "body": body[: config.max_body_chars()],
                    "search_text": text.segment_keywords(f"{name} {body[:2000]}"),
                    "meta": {"mime": str(item.get("mime") or "text/markdown"), "attachment": True},
                    "status": "done",
                    "updated": at,
                },
            )
            indexed.append(doc_id)
    if indexed:
        for item_id in indexed:
            row = db.read_one(_ITEM_SELECT + " WHERE i.account_id = ? AND i.id = ?", (db.current_account(), item_id))
            if row:
                _index_item_with_vector(row, None)
    kick_embedding()
