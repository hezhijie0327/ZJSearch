# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The knowledge domain's HTTP surface on the ZJSearch store.

Thin, HMAC-gated views over the store services -- the same prologue the
other AI routes use (``http.token_payload``): the feature gate answers
404, a bad token 403, malformed input 422.  Responses carry user data, so
every JSON answer sets ``Cache-Control: no-cache``.

The client speaks a few coarse endpoints (list / search / recall /
ingest / delete) with an ``op`` field instead of one route per function.
``ingest`` carries ONLY the user's explicit mutations (memory rows,
templates, a thread rename): every run-derived write (start, settle, the
event log, archives, attachments, resume checkpoints) is the server-side
projection's, never the browser's.
"""

from __future__ import annotations

import logging
import typing as t

import flask

from searx.zjsearch import apikit
from searx.zjsearch.ai.core import security

from searx.zjsearch.store import config
from searx.zjsearch.store.services import reads, writes

logger = logging.getLogger(__name__)


def _json(payload: t.Any, status: int = 200) -> flask.Response:
    return apikit.json(payload, status)


def _int(payload: dict[str, t.Any], key: str, default: int, low: int = 0, high: int = 200) -> int:
    try:
        value = int(payload.get(key) or default)
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def _view_health() -> flask.Response:
    # the health answer names the store's internal counts and its failure
    # detail: gated like every sibling /kb route (the token rides the
    # X-ZJ-Token header -- a GET carries no body)
    apikit.require_token(config.configured())
    return _json(reads.health())


def _view_list() -> flask.Response:
    payload = apikit.require_token(config.configured())
    op = str(payload.get("op") or "")
    if op == "threads":
        return _json({"threads": reads.list_threads(_int(payload, "limit", 40), _int(payload, "offset", 0))})
    if op == "thread_modes":
        return _json({"modes": reads.thread_modes()})
    if op == "reading":
        return _json({"items": reads.list_reading(_int(payload, "limit", 40))})
    if op == "kind":
        return _json({"items": reads.list_kind(str(payload.get("kind") or "source"), _int(payload, "limit", 40))})
    if op == "tag":
        return _json({"items": reads.items_by_tag(str(payload.get("tag") or ""), _int(payload, "limit", 20))})
    if op == "memories":
        return _json({"memories": reads.list_memories(_int(payload, "limit", 40))})
    if op == "stats":
        return _json({"stats": reads.stats()})
    if op == "graph":
        return _json({"graph": reads.graph(_int(payload, "limit", 40))})
    if op == "inspector":
        return _json({"answer": reads.inspector(str(payload.get("threadId") or ""))})
    if op == "item_body":
        return _json({"body": reads.item_body(str(payload.get("id") or ""))})
    if op == "templates":
        return _json({"templates": reads.templates()})
    if op == "thread_tags":
        return _json({"tags": reads.list_thread_tags()})
    if op == "episodes":
        return _json({"episodes": reads.episodes(str(payload.get("q") or ""), _int(payload, "limit", 6))})
    if op == "events":
        return _json({"events": reads.run_events(str(payload.get("runId") or ""), str(payload.get("threadId") or ""))})
    if op == "attachments":
        return _json({"attachments": reads.load_attachments(str(payload.get("threadId") or ""))})
    if op == "resume":
        return _json({"resume": reads.load_resume(str(payload.get("runId") or ""))})
    if op == "export":
        return _json(reads.export_snapshot())
    return _json({"error": f"unknown list op: {op}"}, 422)


def _view_search() -> flask.Response:
    payload = apikit.require_token(config.configured())
    query = str(payload.get("q") or "").strip()
    if not query:
        return _json({"error": "q is required"}, 422)
    kinds = payload.get("kinds") if isinstance(payload.get("kinds"), list) else None
    return _json({"items": reads.search(query, _int(payload, "limit", 24), kinds)})


def _view_recall() -> flask.Response:
    payload = apikit.require_token(config.configured())
    query = str(payload.get("q") or "").strip()
    if not query:
        return _json({"error": "q is required"}, 422)
    kinds = payload.get("kinds") if isinstance(payload.get("kinds"), list) else None
    rerank = bool(payload.get("rerank", True))
    return _json({"items": reads.recall(query, kinds or None, _int(payload, "limit", 8), rerank=rerank)})


def _view_ingest() -> flask.Response:
    """The user's explicit mutations only.  A run's start/settle/events/
    archives/attachments/resume checkpoints are written by the server-side
    projection, so those ops do not exist here."""
    payload = apikit.require_token(config.configured())
    op = str(payload.get("op") or "")
    body = payload.get("payload") if isinstance(payload.get("payload"), dict) else {}
    if op == "memory_save":
        return _json({"memory": writes.save_memory(body)})
    if op == "memory_update":
        writes.update_memory(
            str(body.get("id") or ""), str(body.get("content") or ""), body.get("tags"), body.get("kind")
        )
    elif op == "memory_forget":
        writes.forget_memory(str(body.get("id") or ""))
    elif op == "memory_reinforce":
        writes.reinforce_memory(str(body.get("id") or ""))
    elif op == "memory_confirm":
        writes.set_memory_state(str(body.get("id") or ""), "active")
    elif op == "memory_dismiss":
        writes.forget_memory(str(body.get("id") or ""))
    elif op == "template_save":
        return _json({"template": writes.save_template(body)})
    elif op == "template_delete":
        writes.delete_template(str(body.get("id") or ""))
    elif op == "rename_thread":
        writes.rename_thread(str(body.get("threadId") or ""), str(body.get("title") or ""))
    else:
        return _json({"error": f"unknown ingest op: {op}"}, 422)
    return _json({"ok": True})


def _view_delete_items() -> flask.Response:
    """``DELETE /api/v1/kb/items`` -- one item, a run's data, a thread (its
    whole subtree) or a source by url; the selector rides the body."""
    payload = apikit.require_token(config.configured())
    op = str(payload.get("op") or "")
    if op == "item":
        writes.delete_item(str(payload.get("id") or ""))
    elif op == "run":
        writes.delete_run_data(str(payload.get("id") or ""))
    elif op == "thread":
        writes.delete_thread(str(payload.get("id") or ""))
    elif op == "source":
        writes.delete_source(str(payload.get("url") or ""))
    else:
        return _json({"error": f"unknown delete op: {op}"}, 422)
    return _json({"ok": True})


def _view_reset() -> flask.Response:
    """``DELETE /api/v1/kb`` -- the caller's whole library (the account
    reset; the admin lever is ``DELETE /api/v1/accounts/<account>``)."""
    apikit.require_token(config.configured())
    writes.reset()
    return _json({"ok": True})


def capability() -> dict[str, t.Any] | None:
    """The page-data ``knowledge`` payload: the HMAC token is the only
    value the client needs (the store lives on the server)."""
    if not config.configured():
        return None
    return {"tk": security.issue_token()}


def install(app: flask.Flask) -> None:
    if not config.configured():
        return
    app.add_url_rule(apikit.rule("/kb/health"), "zjsearch_kb_health", _view_health, methods=["GET"])
    app.add_url_rule(apikit.rule("/kb/query"), "zjsearch_kb_query", _view_list, methods=["POST"])
    app.add_url_rule(apikit.rule("/kb/search"), "zjsearch_kb_search", _view_search, methods=["POST"])
    app.add_url_rule(apikit.rule("/kb/recall"), "zjsearch_kb_recall", _view_recall, methods=["POST"])
    app.add_url_rule(apikit.rule("/kb/ingest"), "zjsearch_kb_ingest", _view_ingest, methods=["POST"])
    app.add_url_rule(apikit.rule("/kb/items"), "zjsearch_kb_delete_items", _view_delete_items, methods=["DELETE"])
    app.add_url_rule(apikit.rule("/kb"), "zjsearch_kb_reset", _view_reset, methods=["DELETE"])
