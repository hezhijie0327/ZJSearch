# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The retrieval index (zvec): BM25 + vectors, rebuildable at will.

SQLite is the source of truth; this module owns ONLY the two search
indexes -- ``items`` (sources / documents / calls / tasks / clarify /
templates) and ``memories``.  zvec is an in-process native library with a
single-writer lock, so every access goes through one process-wide lock
and the store must live in a single-worker deployment (the default
granian topology).

zvec requires the vector field on every document, so rows without an
embedding carry a zero vector and ``has_vector = 0``; vector queries
always filter ``has_vector = 1`` while BM25 queries ignore the flag.
"""

from __future__ import annotations

import atexit
import logging
import os
import shutil
import threading

from searx.zjsearch.store import config

logger = logging.getLogger(__name__)

try:
    import zvec  # type: ignore[import-not-found]
except Exception:  # pylint: disable=broad-exception-caught
    zvec = None  # type: ignore[assignment]

_LOCK = threading.RLock()
_STATE: dict[str, object] = {"items": None, "memories": None}
_FALLBACK_DIMS = 1024


def available() -> bool:
    return zvec is not None and config.configured()


def dimensions() -> int:
    """The collection's vector width: the deployment's embedding width
    (default 1024).  A change invalidates every vector -- the service
    compares it against ``meta`` and rebuilds the index."""
    try:
        from searx.zjsearch.ai.llm import embed  # pylint: disable=import-outside-toplevel

        return int(embed.dimensions_of() or _FALLBACK_DIMS)
    except Exception:  # pylint: disable=broad-exception-caught
        return _FALLBACK_DIMS


def _index_root() -> str:
    return os.path.join(config.data_path(), "vectors")


def _item_schema(name: str) -> "zvec.CollectionSchema":
    return zvec.CollectionSchema(  # type: ignore[union-attr]
        name=name,
        fields=[
            zvec.FieldSchema("account_id", zvec.DataType.STRING, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("kind", zvec.DataType.STRING, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("thread_id", zvec.DataType.STRING, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("run_id", zvec.DataType.STRING, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("updated", zvec.DataType.INT64, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("has_vector", zvec.DataType.INT64, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("text", zvec.DataType.STRING, index_param=zvec.FtsIndexParam(tokenizer_name="jieba")),
        ],
        vectors=[
            zvec.VectorSchema(
                "embedding",
                zvec.DataType.VECTOR_FP32,
                dimensions(),
                index_param=zvec.HnswIndexParam(metric_type=zvec.MetricType.COSINE),
            )
        ],
    )


def _memory_schema(name: str) -> "zvec.CollectionSchema":
    return zvec.CollectionSchema(  # type: ignore[union-attr]
        name=name,
        fields=[
            zvec.FieldSchema("account_id", zvec.DataType.STRING, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("kind", zvec.DataType.STRING, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("state", zvec.DataType.STRING, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("has_vector", zvec.DataType.INT64, index_param=zvec.InvertIndexParam()),
            zvec.FieldSchema("text", zvec.DataType.STRING, index_param=zvec.FtsIndexParam(tokenizer_name="jieba")),
        ],
        vectors=[
            zvec.VectorSchema(
                "embedding",
                zvec.DataType.VECTOR_FP32,
                dimensions(),
                index_param=zvec.HnswIndexParam(metric_type=zvec.MetricType.COSINE),
            )
        ],
    )


def _open_or_create(path: str, schema) -> object:
    if os.path.isdir(path):
        return zvec.open(path)  # type: ignore[union-attr]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return zvec.create_and_open(path=path, schema=schema)  # type: ignore[union-attr]


def _ensure() -> dict[str, object]:
    with _LOCK:
        if _STATE["items"] is not None:
            return _STATE
        root = _index_root()
        os.makedirs(root, exist_ok=True)
        _STATE["items"] = _open_or_create(os.path.join(root, "items"), _item_schema("items"))
        _STATE["memories"] = _open_or_create(os.path.join(root, "memories"), _memory_schema("memories"))
        return _STATE


def close() -> None:
    with _LOCK:
        for key in ("items", "memories"):
            collection = _STATE.get(key)
            if collection is not None:
                try:
                    collection.close()  # type: ignore[union-attr]
                except Exception:  # pylint: disable=broad-exception-caught
                    pass
            _STATE[key] = None


def reset() -> None:
    """Drop both indexes (the caller then rebuilds them from SQLite)."""
    with _LOCK:
        close()
        shutil.rmtree(_index_root(), ignore_errors=True)


atexit.register(close)


def _zero_vector() -> list[float]:
    return [0.0] * dimensions()


def _chunks(rows: list[dict], size: int = 512):
    for at in range(0, len(rows), size):
        yield rows[at : at + size]


def _write_docs(collection, rows: list[dict], extra_fields: dict[str, t.Any], *, with_updated: bool) -> None:
    """Upsert vectors, PATCH fields for existing vector-less rows.

    A fields-only write must never replace the stored embedding: the
    settle re-indexes every row it touches, and an upsert with the zero
    placeholder would silently kill semantic recall for rows that were
    already embedded.  Existing docs get ``Collection.update`` (only the
    listed fields change, ``has_vector`` stays); new docs get the zero
    placeholder and wait for the embedding backfill.
    """
    zero = _zero_vector()
    for batch in _chunks(rows):
        ids = [_doc_id(str(row.get("account_id") or "anonymous"), str(row["id"])) for row in batch]
        try:
            existing = collection.fetch(ids, include_vector=False)  # type: ignore[union-attr]
        except Exception:  # pylint: disable=broad-exception-caught
            existing = {}
        patches: list[object] = []
        inserts: list[object] = []
        for row, doc_id in zip(batch, ids):
            fields = {
                "account_id": str(row.get("account_id") or "anonymous"),
                **extra_fields,
                "text": str(row.get("text") or "")[:8000],
            }
            if with_updated:
                fields["updated"] = int(row.get("updated") or 0)
            for key in ("kind", "thread_id", "run_id", "state"):
                if key in extra_fields:
                    fields[key] = str(row.get(key) or "")
            vector = row.get("vector")
            if vector:
                inserts.append(
                    zvec.Doc(
                        id=doc_id,
                        vectors={"embedding": vector},
                        fields={**fields, "has_vector": 1},
                    )
                )
            elif doc_id in existing:
                patches.append(zvec.Doc(id=doc_id, fields=fields))
            else:
                inserts.append(
                    zvec.Doc(
                        id=doc_id,
                        vectors={"embedding": zero},
                        fields={**fields, "has_vector": 0},
                    )
                )
        if patches:
            collection.update(patches)  # type: ignore[union-attr]
        if inserts:
            collection.upsert(inserts)  # type: ignore[union-attr]
    collection.flush()  # type: ignore[union-attr]


def upsert_items(rows: list[dict]) -> None:
    """``rows``: ``{id, kind, thread_id, run_id, updated, text, vector}``;
    ``vector=None`` updates the fields of an existing doc in place and
    inserts the zero placeholder only for a NEW doc."""
    if not rows:
        return
    with _LOCK:
        _write_docs(_ensure()["items"], rows, {"kind": "", "thread_id": "", "run_id": ""}, with_updated=True)


def upsert_memories(rows: list[dict]) -> None:
    if not rows:
        return
    with _LOCK:
        _write_docs(_ensure()["memories"], rows, {"kind": "", "state": ""}, with_updated=False)


def reset_account(account_id: str) -> None:
    """Drop ONE account's index docs (the account-scoped reset)."""
    with _LOCK:
        for key in ("items", "memories"):
            collection = _ensure()[key]
            collection.delete_by_filter(_account_filter(account_id))  # type: ignore[union-attr]
            collection.flush()  # type: ignore[union-attr]


def _doc_id(account_id: str, item_id: str) -> str:
    return f"{account_id}:{item_id}"


def _ids(docs, account_id: str) -> list[tuple[str, float]]:
    prefix = f"{account_id}:"
    result: list[tuple[str, float]] = []
    for doc in docs:
        doc_id = str(doc.id)
        if doc_id.startswith(prefix):
            doc_id = doc_id[len(prefix):]
        result.append((doc_id, float(doc.score or 0.0)))
    return result


def _account_filter(account_id: str) -> str:
    return "account_id = '" + account_id.replace("'", "") + "'"


def _kind_filter(kinds: list[str] | None) -> str:
    if not kinds:
        return ""
    quoted = ",".join("'" + kind.replace("'", "") + "'" for kind in kinds)
    return f"kind IN ({quoted})"


def query_items_text(
    account_id: str, keywords: str, kinds: list[str] | None, limit: int
) -> list[tuple[str, float]]:
    if not keywords:
        return []
    with _LOCK:
        collection = _ensure()["items"]
        query = zvec.Query(
            field_name="text",
            fts=zvec.Fts(match_string=keywords),
            param=zvec.FtsQueryParam(default_operator="AND"),
        )
        clause = _account_filter(account_id)
        kind_clause = _kind_filter(kinds)
        if kind_clause:
            clause = f"{clause} AND {kind_clause}"
        docs = collection.query(queries=query, topk=limit, filter=clause)  # type: ignore[union-attr]
        return _ids(docs, account_id)


def query_items_vector(
    account_id: str, vector: list[float], kinds: list[str] | None, limit: int
) -> list[tuple[str, float]]:
    with _LOCK:
        collection = _ensure()["items"]
        query = zvec.Query(field_name="embedding", vector=vector)
        clause = f"has_vector = 1 AND {_account_filter(account_id)}"
        kind_clause = _kind_filter(kinds)
        if kind_clause:
            clause = f"{clause} AND {kind_clause}"
        docs = collection.query(queries=query, topk=limit, filter=clause)  # type: ignore[union-attr]
        return _ids(docs, account_id)


def query_memories_text(account_id: str, keywords: str, limit: int) -> list[tuple[str, float]]:
    if not keywords:
        return []
    with _LOCK:
        collection = _ensure()["memories"]
        query = zvec.Query(
            field_name="text",
            fts=zvec.Fts(match_string=keywords),
            param=zvec.FtsQueryParam(default_operator="AND"),
        )
        return _ids(collection.query(queries=query, topk=limit, filter=_account_filter(account_id)))  # type: ignore[union-attr]


def query_memories_vector(account_id: str, vector: list[float], limit: int) -> list[tuple[str, float]]:
    with _LOCK:
        collection = _ensure()["memories"]
        query = zvec.Query(field_name="embedding", vector=vector)
        clause = f"has_vector = 1 AND {_account_filter(account_id)}"
        return _ids(collection.query(queries=query, topk=limit, filter=clause), account_id)  # type: ignore[union-attr]


def delete_items(account_id: str, ids: list[str]) -> None:
    if not ids:
        return
    with _LOCK:
        collection = _ensure()["items"]
        for batch in _chunks([{"id": value} for value in ids], 512):
            collection.delete([_doc_id(account_id, str(row["id"])) for row in batch])  # type: ignore[union-attr]
        collection.flush()  # type: ignore[union-attr]


def delete_memories(account_id: str, ids: list[str]) -> None:
    if not ids:
        return
    with _LOCK:
        collection = _ensure()["memories"]
        for batch in _chunks([{"id": value} for value in ids], 512):
            collection.delete([_doc_id(account_id, str(row["id"])) for row in batch])  # type: ignore[union-attr]
        collection.flush()  # type: ignore[union-attr]