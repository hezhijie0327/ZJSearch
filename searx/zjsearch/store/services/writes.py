# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The store's write layer: the user-visible mutations (memory,
templates, attachments, rename/delete/reset), the run-row bootstrap and
the embedding backfill worker.  Run-derived writes live in
:py:mod:`searx.zjsearch.store.pipeline.projection`.
"""

import json
import logging
import os
import re
import threading
import time
import typing as t

from searx.zjsearch.ai.llm import embed as embed_service
from searx.zjsearch.ai.llm import rerank as rerank_service
from searx.zjsearch.store import config
from searx.zjsearch.store.core import db, index, text
from searx.zjsearch.store.core.rows import (
    _ITEM_SELECT,
    _MAX_INDEX_TEXT,
    _item_json,
    _memories_by_ids,
    _memory_json,
    _parse_json,
    _rows_by_ids,
    _sections_payload,
    _thread_json,
    now_ms,
)

logger = logging.getLogger(__name__)

# extra state: the embedding backfill's single-flight guard
_EMBED_LOCK = threading.Lock()
_EMBED_RUNNING = False


def record_usage(kind: str, model: str | None, usage: dict[str, t.Any] | None) -> None:
    if not usage:
        return
    input_tokens = int(usage.get("input") or usage.get("prompt_tokens") or 0)
    output_tokens = int(usage.get("output") or usage.get("completion_tokens") or 0)
    try:
        with db.write_tx() as conn:
            conn.execute(
                "INSERT INTO usage_events (account_id, kind, model, calls, input_tokens, output_tokens, at)"
                " VALUES (?, ?, ?, 1, ?, ?, ?)",
                (db.current_account(), kind, model or "", input_tokens, output_tokens, now_ms()),
            )
    except Exception:  # pylint: disable=broad-exception-caught
        pass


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


def _upsert_thread(
    conn,
    thread_id: str,
    *,
    title: str | None,
    preview: str | None,
    manual: bool,
    at: float,
    title_if_new: str | None = None,
) -> None:
    """``title`` rides every update (the late title pass); ``title_if_new``
    is the FIRST-RUN FALLBACK -- the question names a thread nobody has
    titled yet (the creation insert only), so a follow-up run's start can
    never rename the thread to its own question and the generated title
    survives it."""
    row = conn.execute(
        "SELECT id, title, title_manual, preview FROM threads WHERE account_id = ? AND id = ?",
        (db.current_account(), thread_id),
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO threads (account_id, id, title, title_manual, preview, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                db.current_account(),
                thread_id,
                (title or title_if_new or "")[:160],
                1 if manual else 0,
                (preview or "")[:400],
                at,
                at,
            ),
        )
        return
    locked = int(row["title_manual"] or 0)
    next_title = row["title"] if locked or not title else title[:160]
    next_preview = (preview or "")[:400] if preview is not None else row["preview"]
    conn.execute(
        "UPDATE threads SET title = ?, preview = ?, updated = ? WHERE account_id = ? AND id = ?",
        (next_title, next_preview, at, db.current_account(), thread_id),
    )


def _upsert_item(conn, item: dict[str, t.Any]) -> None:
    existing = conn.execute(
        "SELECT id, body, tags_json, meta_json FROM items WHERE account_id = ? AND id = ?",
        (db.current_account(), item["id"]),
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
        return
    # A re-cited source must keep the archive's FULL body (the settle's
    # snippet is shorter), its accumulated tags and its crawled meta; an
    # empty incoming value never erases what a previous write established.
    old_body = str(existing["body"] or "")
    new_body = str(item.get("body", ""))
    body = new_body if len(new_body) >= len(old_body) else old_body
    old_tags = _parse_json(existing["tags_json"], [])
    old_meta = _parse_json(existing["meta_json"], {})
    old_tag_list = [str(tag) for tag in old_tags] if isinstance(old_tags, list) else []
    tags = text.unique_tags([*old_tag_list, *(item.get("tags") or [])])
    meta = {**(old_meta if isinstance(old_meta, dict) else {}), **(item.get("meta") or {})}
    search_text = str(item.get("search_text", "")) or ""
    if not search_text:
        row = conn.execute(
            "SELECT search_text FROM items WHERE account_id = ? AND id = ?",
            (db.current_account(), item["id"]),
        ).fetchone()
        search_text = str(row["search_text"] or "") if row else ""
    conn.execute(
        """UPDATE items SET title=?, body=?, head=?, search_text=?, tags_json=?, meta_json=?,
             status=?, updated=? WHERE account_id = ? AND id=?""",
        (
            item.get("title", ""),
            body,
            text.head_of(body),
            search_text,
            json.dumps(tags, ensure_ascii=False),
            json.dumps(meta, ensure_ascii=False),
            item.get("status", "done"),
            item["updated"],
            db.current_account(),
            item["id"],
        ),
    )
    if body != old_body:
        # the text changed: the stored vector is stale -- let the backfill
        # re-embed (the index keeps the old vector until it lands)
        conn.execute(
            "UPDATE items SET embed_model = NULL WHERE account_id = ? AND id = ?",
            (db.current_account(), item["id"]),
        )


def start_run(payload: dict[str, t.Any], reset: bool = False) -> None:
    """Open (or re-open) a run row as streaming.  ``reset`` clears the
    previous attempt's answer/tags -- a retry on the same run id must not
    present the dead attempt's result as the live one; a CONTINUE keeps
    them (the resumed settle replaces the answer in place)."""
    thread_id = str(payload.get("threadId") or "")
    run_no = int(payload.get("runNo") or 0)
    q = str(payload.get("q") or "")
    at = float(payload.get("startedAt") or now_ms())
    if not thread_id or run_no <= 0:
        return
    run_id = f"{thread_id}:{run_no}"
    reset_sql = ", answer='', usage_json=NULL, tags_json='[]', sections_json=NULL" if reset else ""
    with db.write_tx() as conn:
        # title_if_new: the question names a thread NOBODY has titled yet;
        # an ongoing thread keeps its generated/manual title through a
        # follow-up run's start (a run start may never rename the thread)
        _upsert_thread(conn, thread_id, title=None, preview=None, manual=False, at=at, title_if_new=q[:160])
        conn.execute(
            """INSERT INTO runs (account_id, id, thread_id, run_no, q, mode, model, status, started_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'streaming', ?)
               ON CONFLICT (account_id, id) DO UPDATE SET q=excluded.q, mode=excluded.mode,
                 status='streaming', started_at=excluded.started_at, settled_at=NULL""" + reset_sql,
            (
                db.current_account(),
                run_id,
                thread_id,
                run_no,
                q[:300],
                str(payload.get("mode") or ""),
                payload.get("model"),
                at,
            ),
        )


def archive_document(payload: dict[str, t.Any]) -> None:
    url = str(payload.get("url") or "")
    body = str(payload.get("body") or "")
    if not url or not body:
        return
    url_hash = text.url_hash(url)
    at = now_ms()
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
    row = db.read_one(_ITEM_SELECT + " WHERE i.account_id = ? AND i.id = ?", (db.current_account(), f"src:{url_hash}"))
    if row:
        _index_item_with_vector(row, None)
    kick_embedding()


def _reinforce_memory_row(account: str, memory_id: str) -> None:
    at = now_ms()
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE memories SET strength = strength + 1, last_seen = ?, updated = ? WHERE account_id = ? AND id = ?",
            (at, at, account, memory_id),
        )


def _clean_tags(raw: t.Any) -> str:
    """A memory's concept tags as the stored JSON array: trimmed, capped at
    40 chars each, deduped and limited to 8 -- the same vocabulary the
    source/document rows carry."""
    if not isinstance(raw, list):
        return "[]"
    seen: list[str] = []
    for item in raw:
        tag = str(item).strip()[:40]
        if tag and tag not in seen:
            seen.append(tag)
    return json.dumps(seen[:8], ensure_ascii=False)


def save_memory(payload: dict[str, t.Any]) -> dict[str, t.Any] | None:
    body = str(payload.get("content") or payload.get("body") or "").strip()[:300]
    if not body:
        return None
    account = db.current_account()
    # exact-body dedupe first (free), then the cosine near-dup gate: a
    # rephrased fact reinforces the stored row instead of duplicating it
    existing = db.read_one("SELECT id FROM memories WHERE account_id = ? AND body = ?", (account, body))
    if existing is not None:
        _reinforce_memory_row(account, str(existing["id"]))
        row = db.read_one("SELECT * FROM memories WHERE account_id = ? AND id = ?", (account, str(existing["id"])))
        return _memory_json(row) if row else None
    if embed_service.enabled() and embed_service.configured():
        try:
            result = embed_service.run_batch([body], timeout=8.0)
        except Exception:  # pylint: disable=broad-exception-caught
            result = None
        if result:
            vectors, model, usage = result
            record_usage("embed", model, usage)
            if vectors:
                try:
                    hits = index.query_memories_vector(account, list(vectors[0]), 1)
                except Exception:  # pylint: disable=broad-exception-caught
                    hits = []
                if hits and hits[0][1] < 0.08:  # cosine distance < .08 => cosine > .92
                    _reinforce_memory_row(account, hits[0][0])
                    row = db.read_one("SELECT * FROM memories WHERE account_id = ? AND id = ?", (account, hits[0][0]))
                    return _memory_json(row) if row else None
    at = now_ms()
    memory_id = f"mem:{int(at):x}{os.urandom(2).hex()}"
    with db.write_tx() as conn:
        conn.execute(
            """INSERT INTO memories (account_id, id, kind, body, origin, state, strength, host, tags_json,
                 search_text, created, updated, last_seen) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)""",
            (
                account,
                memory_id,
                str(payload.get("kind") or "fact"),
                body,
                str(payload.get("origin") or "model"),
                str(payload.get("state") or "active"),
                payload.get("host"),
                _clean_tags(payload.get("tags")),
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


def update_memory(memory_id: str, content: str, tags: t.Any = None, kind: t.Any = None) -> None:
    body = (content or "").strip()[:300]
    if not body or not memory_id:
        return
    if kind not in ("fact", "procedure", "lesson"):
        kind = None
    at = now_ms()
    with db.write_tx() as conn:
        if tags is None and kind is None:
            conn.execute(
                "UPDATE memories SET body=?, search_text=?, updated=?, last_seen=? WHERE account_id=? AND id=?",
                (body, text.segment_keywords(body), at, at, db.current_account(), memory_id),
            )
        else:
            conn.execute(
                "UPDATE memories SET body=?, tags_json=COALESCE(?, tags_json), kind=COALESCE(?, kind),"
                " search_text=?, updated=?, last_seen=? WHERE account_id=? AND id=?",
                (
                    body,
                    _clean_tags(tags) if tags is not None else None,
                    kind,
                    text.segment_keywords(body),
                    at,
                    at,
                    db.current_account(),
                    memory_id,
                ),
            )
    row = db.read_one("SELECT * FROM memories WHERE account_id = ? AND id = ?", (db.current_account(), memory_id))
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
    at = now_ms()
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE memories SET strength = strength + 1, last_seen = ?, updated = ? WHERE account_id = ? AND id = ?",
            (at, at, db.current_account(), memory_id),
        )


def set_memory_state(memory_id: str, state: str) -> None:
    at = now_ms()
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
    at = now_ms()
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
                (
                    db.current_account(),
                    run_id,
                    seq,
                    json.dumps(event.get("data") or {}, ensure_ascii=False),
                    float(event.get("occurredAt") or now_ms()),
                ),
            )


# ------------------------------------------------------------- attachments


_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,80}")
"""A store id that may join a filesystem path: the client-minted uuid
shape (letters, digits, hyphen, underscore) and nothing else."""

ATTACHMENT_MAX_BYTES = 20 * 1024 * 1024
"""The store-side per-attachment envelope (the upload route's own
cap); the route caps its lanes too -- this is the belt to that."""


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
    # every id joins a filesystem path (run_id's ':' becomes '_'); ids
    # outside the minted shapes never reach a join -- the route validates
    # the thread id, this is the writer's own gate
    if not _ID_RE.fullmatch(thread_id) or not _ID_RE.fullmatch(run_id.replace(":", "-")):
        logger.warning("store: attachments dropped for an unusable run identity %r", run_id[:64])
        return
    base = os.path.join(config.data_path(), "attachments")
    os.makedirs(base, exist_ok=True)
    at = now_ms()
    with db.write_tx() as conn:
        for position, item in enumerate(items):
            attachment_id = f"{run_id}:a{position + 1}"
            path = os.path.join(base, attachment_id.replace(":", "_"))
            raw = _attachment_bytes(str(item.get("data") or ""))
            if len(raw) > ATTACHMENT_MAX_BYTES:
                logger.warning("store: attachment %s dropped (%d bytes over the cap)", attachment_id, len(raw))
                continue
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


def save_resume(run_id: str, thread_id: str, resume_key: str | None = None, context: t.Any = None) -> None:
    if not run_id:
        return
    at = now_ms()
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


def bump_resume_attempts(run_id: str) -> None:
    """The boot-time auto-resume's crash guard: one bump per admitted
    attempt -- a run that keeps dying on boot crosses the attempt cap
    and stops being a candidate."""
    with db.write_tx() as tx:
        tx.execute(
            """UPDATE run_resume SET resume_attempts = resume_attempts + 1
               WHERE account_id = ? AND run_id = ?""",
            (db.current_account(), run_id),
        )


def clear_resume(run_id: str) -> None:
    with db.write_tx() as conn:
        conn.execute("DELETE FROM run_resume WHERE account_id = ? AND run_id = ?", (db.current_account(), run_id))


# ------------------------------------------------- run lifecycle (server)


def rename_thread(thread_id: str, title: str) -> None:
    title = (title or "").strip()[:160]
    if not title:
        return
    with db.write_tx() as conn:
        conn.execute(
            "UPDATE threads SET title = ?, title_manual = 1 WHERE account_id = ? AND id = ?",
            (title, db.current_account(), thread_id),
        )


def _attachment_paths(run_ids: list[str]) -> list[str]:
    if not run_ids:
        return []
    account = db.current_account()
    placeholders = ",".join("?" for _ in run_ids)
    rows = db.read(
        f"SELECT storage_path FROM attachments WHERE account_id = ? AND run_id IN ({placeholders})",
        [account, *run_ids],
    )
    return [str(row["storage_path"] or "") for row in rows if str(row["storage_path"] or "")]


def _drop_files(paths: list[str]) -> None:
    for path in paths:
        try:
            os.unlink(path)
        except OSError:
            continue


def delete_item(item_id: str) -> None:
    if item_id.startswith("run:"):
        _delete_run(item_id[4:])
        return
    removed_files: list[str] = []
    with db.write_tx() as conn:
        row = conn.execute(
            "SELECT id, kind, run_id FROM items WHERE account_id = ? AND id = ?",
            (db.current_account(), item_id),
        ).fetchone()
        if row is None:
            return
        kind = str(row["kind"])
        if kind == "source":
            conn.execute(
                "DELETE FROM citations WHERE account_id = ? AND source_id = ?", (db.current_account(), item_id)
            )
        elif kind == "document":
            removed_files = _attachment_paths([str(row["run_id"])]) if row["run_id"] else []
        conn.execute("DELETE FROM items WHERE account_id = ? AND id = ?", (db.current_account(), item_id))
    _drop_files(removed_files)
    try:
        index.delete_items(db.current_account(), [item_id])
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def delete_thread(thread_id: str) -> None:
    account = db.current_account()
    item_ids = [
        str(row["id"])
        for row in db.read("SELECT id FROM items WHERE account_id = ? AND thread_id = ?", (account, thread_id))
    ]
    run_ids = [
        str(row["id"])
        for row in db.read("SELECT id FROM runs WHERE account_id = ? AND thread_id = ?", (account, thread_id))
    ]
    removed_files = _attachment_paths(run_ids)
    with db.write_tx() as conn:
        conn.execute("DELETE FROM citations WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute(
            "DELETE FROM run_events WHERE account_id = ? AND run_id IN (SELECT id FROM runs WHERE account_id = ? AND thread_id = ?)",
            (account, account, thread_id),
        )
        conn.execute("DELETE FROM runs WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute("DELETE FROM items WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute("DELETE FROM attachments WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute("DELETE FROM run_resume WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute("DELETE FROM thread_shares WHERE account_id = ? AND thread_id = ?", (account, thread_id))
        conn.execute("DELETE FROM threads WHERE account_id = ? AND id = ?", (account, thread_id))
    _drop_files(removed_files)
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


def _delete_run(run_id: str) -> None:
    account = db.current_account()
    rows = db.read("SELECT id FROM items WHERE account_id = ? AND run_id = ?", (account, run_id))
    item_ids = [str(row["id"]) for row in rows]
    removed_files = _attachment_paths([run_id])
    with db.write_tx() as conn:
        conn.execute("DELETE FROM run_events WHERE account_id = ? AND run_id = ?", (account, run_id))
        conn.execute("DELETE FROM runs WHERE account_id = ? AND id = ?", (account, run_id))
        conn.execute("DELETE FROM citations WHERE account_id = ? AND run_id = ?", (account, run_id))
        conn.execute("DELETE FROM items WHERE account_id = ? AND run_id = ?", (account, run_id))
        conn.execute("DELETE FROM attachments WHERE account_id = ? AND run_id = ?", (account, run_id))
        conn.execute("DELETE FROM run_resume WHERE account_id = ? AND run_id = ?", (account, run_id))
    _drop_files(removed_files)
    try:
        index.delete_items(db.current_account(), item_ids)
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def delete_run_data(run_id: str) -> None:
    _delete_run(run_id)


def reset() -> None:
    """The current account's nuclear option: its rows, its index docs and
    its attachment files go; the schema and the store identity stay."""
    reset_account_data(db.current_account())


def reset_account_data(account: str) -> int:
    """ONE account's nuclear option (the admin's storage lever): every
    row, index doc, attachment file AND the identity furniture (API keys,
    preferences, unclaimed uploads) of ``account`` goes.  Returns the
    number of files removed.

    This is the ACCOUNT wipe, not the library reset: ``DELETE
    /api/v1/kb`` keeps the caller's keys and preferences (they are not
    library data), while an admin deleting an account must leave nothing
    behind -- a surviving key would keep authenticating the deleted
    account."""
    rows = db.read("SELECT storage_path FROM attachments WHERE account_id = ?", (account,))
    paths = [str(row["storage_path"] or "") for row in rows if str(row["storage_path"] or "")]
    uploads = db.read("SELECT storage_path FROM uploads WHERE account_id = ?", (account,))
    paths += [str(row["storage_path"] or "") for row in uploads if str(row["storage_path"] or "")]
    db.reset(account)
    with db.write_tx() as conn:
        conn.execute("DELETE FROM api_keys WHERE account_id = ?", (account,))
        conn.execute("DELETE FROM prefs WHERE account_id = ?", (account,))
        conn.execute("DELETE FROM uploads WHERE account_id = ?", (account,))
        # the profile row is identity furniture too: a wiped account's
        # custom display name must not answer the next login's resolution
        conn.execute("DELETE FROM accounts WHERE account_id = ?", (account,))
    index.reset_account(account)
    _drop_files(paths)
    return len(paths)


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
        # THE WORKER DRAINS EVERY ACCOUNT: the kicker's account used to be
        # resolved INSIDE this thread -- a fresh thread's contextvar is
        # empty, so an oidc deployment's items never embedded (the queries
        # chased the shared account forever).  The pending set is read with
        # explicit account ids; no contextvar rides a worker thread.
        while True:
            if not embed_service.enabled() or not embed_service.configured():
                break
            accounts = [
                str(row["account_id"])
                for row in db.read(
                    "SELECT DISTINCT account_id FROM items WHERE embed_model IS NULL"
                    " AND kind IN ('source','document') AND (title <> '' OR head <> '') LIMIT 8"
                )
            ]
            accounts += [
                str(row["account_id"])
                for row in db.read(
                    "SELECT DISTINCT account_id FROM memories WHERE embed_model IS NULL AND body <> '' LIMIT 8"
                )
                if str(row["account_id"]) not in accounts
            ]
            if not accounts:
                break
            progressed = False
            for account in accounts:
                if _embed_account(account):
                    progressed = True
            if not progressed:
                break
    finally:
        with _EMBED_LOCK:
            _EMBED_RUNNING = False


def _embed_account(account: str) -> bool:
    """One account's backfill pass over its pending items AND memories;
    ``True`` when anything embedded (the caller drains until a full pass
    makes no progress)."""
    progressed = False
    rows = db.read(
        """SELECT * FROM items WHERE account_id = ? AND embed_model IS NULL
           AND kind IN ('source','document') AND (title <> '' OR head <> '')
           LIMIT 16""",
        (account,),
    )
    if rows:
        texts = [f"{row['title'] or ''}\n{row['head'] or ''}".strip()[:4000] for row in rows]
        try:
            result = embed_service.run_batch(texts, timeout=60.0)
        except Exception as err:  # pylint: disable=broad-except
            logger.warning("zjsearch knowledge: embedding backfill failed: %s", err)
            result = None
        if result:
            vectors, model, usage = result
            if len(vectors) == len(rows):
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
                record_usage("embed", model, usage)
                progressed = True
    mem_rows = db.read(
        """SELECT * FROM memories WHERE account_id = ? AND embed_model IS NULL
           AND body <> '' LIMIT 16""",
        (account,),
    )
    if mem_rows:
        texts = [str(row["body"] or "")[:4000] for row in mem_rows]
        try:
            result = embed_service.run_batch(texts, timeout=60.0)
        except Exception as err:  # pylint: disable=broad-except
            logger.warning("zjsearch knowledge: memory embedding failed: %s", err)
            result = None
        if result:
            vectors, model, usage = result
            if len(vectors) == len(mem_rows):
                mem_docs = [
                    {
                        "account_id": account,
                        "id": row["id"],
                        "kind": row["kind"],
                        "state": row["state"],
                        "text": str(row["body"] or "")[:8000],
                        "vector": list(vector),
                    }
                    for row, vector in zip(mem_rows, vectors)
                ]
                try:
                    index.upsert_memories(mem_docs)
                except Exception as err:  # pylint: disable=broad-exception-caught
                    logger.warning("zjsearch knowledge: the memory embed batch failed: %s", err)
                with db.write_tx() as conn:
                    conn.executemany(
                        "UPDATE memories SET embed_model = ? WHERE account_id = ? AND id = ?",
                        [(model, account, row["id"]) for row in mem_rows],
                    )
                record_usage("embed", model, usage)
                progressed = True
    return progressed
