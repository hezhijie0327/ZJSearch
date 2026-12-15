# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The episodic->semantic document layer: a recurring topic cluster
keeps ONE living primer document and each settled run appends its own
contribution line.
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
    kick_embedding,
)

logger = logging.getLogger(__name__)

def consolidate_primer(q: str, answer: str, tags: list[str]) -> None:
    """The episodic->semantic document layer: a recurring topic cluster
    (three runs sharing a tag) keeps ONE living primer document, each run
    appending its own contribution line.  Server-side now -- the settle
    runs whether or not a client is attached."""
    cluster = text.unique_tags([str(tag) for tag in tags if str(tag).strip()])[:6]
    body_answer = (answer or "").strip()
    if not cluster or not body_answer:
        return
    date = __import__("time").strftime("%Y-%m-%d")
    head = " ".join(body_answer.split())[:200]
    title = (q or "").strip()[:120] or "(untitled run)"
    line = f"- [{date}] {title} -- {head}" if head else f"- [{date}] {title}"
    account = db.current_account()
    found = None
    for row in db.read(
        """SELECT id, body, tags_json, embed_model FROM items
           WHERE account_id = ? AND kind = 'document'
             AND json_extract(meta_json, '$.primer') = 1
           ORDER BY updated DESC LIMIT 20""",
        (account,),
    ):
        row_tags = _parse_json(row["tags_json"], [])
        if isinstance(row_tags, list) and set(str(tag) for tag in row_tags) & set(cluster):
            found = row
            break
    if found is not None:
        if len(str(found["body"] or "")) >= 6000 or line in str(found["body"] or ""):
            return
        body = f"{found['body']}\n{line}"
        at = now_ms()
        with db.write_tx() as conn:
            conn.execute(
                """UPDATE items SET body = ?, head = ?, search_text = ?, embed_model = NULL,
                     updated = ? WHERE account_id = ? AND id = ?""",
                (body, text.head_of(body), text.segment_keywords(body[:4000]), at, account, str(found["id"])),
            )
        row = db.read_one(_ITEM_SELECT + " WHERE i.account_id = ? AND i.id = ?", (account, str(found["id"])))
        if row:
            _index_item_with_vector(row, None)
        kick_embedding()
        return
    # the recurrence gate: the CURRENT run's row included
    siblings = db.read(
        "SELECT tags_json FROM runs WHERE account_id = ? ORDER BY started_at DESC LIMIT 200",
        (account,),
    )
    hits = 0
    for row in siblings:
        run_tags = _parse_json(row["tags_json"], [])
        if isinstance(run_tags, list) and set(str(tag) for tag in run_tags) & set(cluster):
            hits += 1
    if hits < 3:
        return
    primer_id = f"primer:{int(now_ms()):x}{os.urandom(2).hex()}"
    primer_title = f"{cluster[0]} · primer"
    existing = db.read_one(
        """SELECT id FROM items WHERE account_id = ? AND kind = 'document'
           AND json_extract(meta_json, '$.primer') = 1 AND title = ?""",
        (account, primer_title),
    )
    if existing is not None:
        return
    body = f"# {cluster[0]}\n\n{line}"
    at = now_ms()
    with db.write_tx() as conn:
        _upsert_item(
            conn,
            {
                "id": primer_id,
                "kind": "document",
                # a primer is a LIVING cross-thread document: deleting the
                # thread that happened to mint it must not delete the map
                "title": primer_title,
                "body": body,
                "search_text": text.segment_keywords(" ".join(cluster)),
                "tags": cluster,
                "meta": {"primer": True, "cluster": cluster},
                "status": "done",
                "updated": at,
            },
        )
    row = db.read_one(_ITEM_SELECT + " WHERE i.account_id = ? AND i.id = ?", (account, primer_id))
    if row:
        _index_item_with_vector(row, None)
    kick_embedding()


# ----------------------------------------------------- tag normalization
