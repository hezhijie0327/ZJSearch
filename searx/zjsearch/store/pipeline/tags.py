# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The tag graph's semantic layer: a single-flight background pass
folds raw tag sets into concept tags through ONE small structured
completion; failure keeps the raw tags.
"""

import json
import logging
import os
import threading
import time
import typing as t

from searx.zjsearch.ai.llm import embed as embed_service
from searx.zjsearch.auth import service as auth_service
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

from searx.zjsearch.store.services.writes import record_usage

logger = logging.getLogger(__name__)

_TAG_NORMALIZE_SCHEMA: dict[str, t.Any] = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["tags"],
                "properties": {"tags": {"type": "array", "items": {"type": "string"}}},
            },
        },
    },
}

_NORMALIZE_LOCK = threading.Lock()
_NORMALIZE_ACTIVE = False


def kick_tag_normalize() -> None:
    """The tag graph's semantic layer: a debounced background pass folds a
    batch of raw tag sets into concept tags (ONE small structured
    completion).  Idempotent, single-flight, fail-open -- an unconfigured
    transport leaves the raw tags."""
    global _NORMALIZE_ACTIVE  # pylint: disable=global-statement
    with _NORMALIZE_LOCK:
        if _NORMALIZE_ACTIVE:
            return
        _NORMALIZE_ACTIVE = True
    # the account rides the kick (the worker thread never inherits the
    # submitter's contextvar)
    threading.Thread(
        target=_tag_normalize_worker, args=(auth_service.capture(),), daemon=True, name="zjsearch-tag-normalize"
    ).start()


def _tag_normalize_worker(account: str) -> None:
    global _NORMALIZE_ACTIVE  # pylint: disable=global-statement
    auth_service.set_account(account)
    try:
        import time  # pylint: disable=import-outside-toplevel

        from searx.zjsearch.ai.llm import config as llm_config  # pylint: disable=import-outside-toplevel
        from searx.zjsearch.ai.llm import jsongate  # pylint: disable=import-outside-toplevel
        from searx.zjsearch.ai.prompts import extractor  # pylint: disable=import-outside-toplevel

        cfg = llm_config.llm_cfg()
        if not llm_config.configured(cfg):
            return
        # the settle's tag pass arrives right after the run; a short grace
        # lets the batch coalesce instead of one completion per row
        time.sleep(2.0)
        for _batch in range(4):
            rows = db.read(
                """SELECT id, tags_json, meta_json FROM items
                   WHERE account_id = ? AND tags_json <> '[]'
                     AND json_extract(meta_json, '$.tnormed') IS NOT 1
                   ORDER BY updated DESC LIMIT 24""",
                (db.current_account(),),
            )
            if not rows:
                return
            clean = []
            for row in rows:
                tags = _parse_json(row["tags_json"], [])
                clean.append([str(tag)[:60] for tag in tags if str(tag).strip()][:12])
            value, usage = jsongate.json_completion(
                cfg,
                [
                    {"role": "system", "content": extractor.TAGS_NORMALIZE_SYSTEM},
                    {
                        "role": "user",
                        "content": "<items>\n" + json.dumps([{"tags": tags} for tags in clean], ensure_ascii=False) + "\n</items>",
                    },
                ],
                "tag_normalize",
                _TAG_NORMALIZE_SCHEMA,
            )
            value = value or {}
            out_items = value.get("items")
            if not isinstance(out_items, list) or len(out_items) != len(rows):
                return  # fail open: the raw tags stay, a later settle retries
            changed: list[str] = []
            with db.write_tx() as conn:
                for row, item in zip(rows, out_items):
                    raw = item.get("tags") if isinstance(item, dict) else None
                    tags = (
                        text.unique_tags([str(tag).strip()[:40] for tag in raw if str(tag).strip()])[:6]
                        if isinstance(raw, list)
                        else []
                    )
                    meta = _parse_json(row["meta_json"], {})
                    if not isinstance(meta, dict):
                        meta = {}
                    meta["tnormed"] = True
                    conn.execute(
                        """UPDATE items SET tags_json = ?, meta_json = ? WHERE account_id = ? AND id = ?""",
                        (
                            json.dumps(tags, ensure_ascii=False),
                            json.dumps(meta, ensure_ascii=False),
                            db.current_account(),
                            str(row["id"]),
                        ),
                    )
                    changed.append(str(row["id"]))
            if changed:
                rows_by_id = _rows_by_ids(changed)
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
                    for row in rows_by_id.values()
                ]
                if docs:
                    try:
                        index.upsert_items(docs)
                    except Exception as err:  # pylint: disable=broad-exception-caught
                        logger.warning("zjsearch knowledge: the tag reindex failed: %s", err)
                record_usage("tag_normalize", None, usage if isinstance(usage, dict) else None)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("zjsearch knowledge: tag normalization failed", exc_info=True)
    finally:
        with _NORMALIZE_LOCK:
            _NORMALIZE_ACTIVE = False
