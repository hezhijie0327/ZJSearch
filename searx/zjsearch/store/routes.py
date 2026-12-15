# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The knowledge domain's HTTP surface on the ZJSearch store.

Thin, HMAC-gated views over :py:mod:`service` -- the same prologue the
other AI routes use (``http.token_payload``): the feature gate answers
404, a bad token 403, malformed input 422.  Responses carry user data, so
every JSON answer sets ``Cache-Control: no-cache``.

The client talks in a few coarse endpoints (list / search / recall /
ingest / delete) with an ``op`` field instead of one route per function:
one round trip per user action, and the server keeps the transaction
boundaries.
"""

from __future__ import annotations

import logging
import typing as t

import flask

from searx.zjsearch.ai.api import http
from searx.zjsearch.ai.core import security

from searx.zjsearch.store import config, service

logger = logging.getLogger(__name__)


def _json(payload: t.Any, status: int = 200) -> flask.Response:
    response = flask.jsonify(payload)
    response.status_code = status
    response.headers["Cache-Control"] = "no-cache"
    return response


def _int(payload: dict[str, t.Any], key: str, default: int, low: int = 0, high: int = 200) -> int:
    try:
        value = int(payload.get(key) or default)
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def _view_health() -> flask.Response:
    return _json(service.health())


def _view_list() -> flask.Response:
    payload = http.token_payload(gate=config.configured())
    op = str(payload.get("op") or "")
    if op == "threads":
        return _json({"threads": service.list_threads(_int(payload, "limit", 40), _int(payload, "offset", 0))})
    if op == "thread_modes":
        return _json({"modes": service.thread_modes()})
    if op == "reading":
        return _json({"items": service.list_reading(_int(payload, "limit", 40))})
    if op == "kind":
        return _json({"items": service.list_kind(str(payload.get("kind") or "source"), _int(payload, "limit", 40))})
    if op == "tag":
        return _json({"items": service.items_by_tag(str(payload.get("tag") or ""), _int(payload, "limit", 20))})
    if op == "memories":
        return _json({"memories": service.list_memories(_int(payload, "limit", 40))})
    if op == "stats":
        return _json({"stats": service.stats()})
    if op == "graph":
        return _json({"graph": service.graph(_int(payload, "limit", 40))})
    if op == "inspector":
        return _json({"answer": service.inspector(str(payload.get("threadId") or ""))})
    if op == "item_body":
        return _json({"body": service.item_body(str(payload.get("id") or ""))})
    if op == "templates":
        return _json({"templates": service.templates()})
    if op == "thread_tags":
        return _json({"tags": service.list_thread_tags()})
    if op == "episodes":
        return _json(
            {"episodes": service.episodes(str(payload.get("q") or ""), _int(payload, "limit", 6))}
        )
    if op == "events":
        return _json({"events": service.run_events(str(payload.get("runId") or ""), str(payload.get("threadId") or ""))})
    if op == "attachments":
        return _json({"attachments": service.load_attachments(str(payload.get("threadId") or ""))})
    if op == "resume":
        return _json({"resume": service.load_resume(str(payload.get("runId") or ""))})
    if op == "export":
        return _json(service.export_snapshot())
    return _json({"error": f"unknown list op: {op}"}, 422)


def _view_search() -> flask.Response:
    payload = http.token_payload(gate=config.configured())
    query = str(payload.get("q") or "").strip()
    if not query:
        return _json({"error": "q is required"}, 422)
    kinds = payload.get("kinds") if isinstance(payload.get("kinds"), list) else None
    return _json({"items": service.search(query, _int(payload, "limit", 24), kinds)})


def _view_recall() -> flask.Response:
    payload = http.token_payload(gate=config.configured())
    query = str(payload.get("q") or "").strip()
    if not query:
        return _json({"error": "q is required"}, 422)
    kinds = payload.get("kinds") if isinstance(payload.get("kinds"), list) else None
    rerank = bool(payload.get("rerank", True))
    return _json({"items": service.recall(query, kinds or None, _int(payload, "limit", 8), rerank=rerank)})


def _view_ingest() -> flask.Response:
    payload = http.token_payload(gate=config.configured())
    op = str(payload.get("op") or "")
    body = payload.get("payload") if isinstance(payload.get("payload"), dict) else {}
    if op == "start":
        service.start_run(body)
    elif op == "settle":
        service.settle_run(body)
    elif op == "archive":
        service.archive_document(body)
    elif op == "memory_save":
        return _json({"memory": service.save_memory(body)})
    elif op == "memory_update":
        service.update_memory(str(body.get("id") or ""), str(body.get("content") or ""))
    elif op == "memory_forget":
        service.forget_memory(str(body.get("id") or ""))
    elif op == "memory_reinforce":
        service.reinforce_memory(str(body.get("id") or ""))
    elif op == "memory_confirm":
        service.set_memory_state(str(body.get("id") or ""), "active")
    elif op == "memory_dismiss":
        service.forget_memory(str(body.get("id") or ""))
    elif op == "template_save":
        return _json({"template": service.save_template(body)})
    elif op == "template_delete":
        service.delete_template(str(body.get("id") or ""))
    elif op == "events":
        service.append_events(str(body.get("runId") or ""), body.get("events") or [])
    elif op == "attachment_save":
        service.save_attachments(str(body.get("threadId") or ""), str(body.get("runId") or ""), body.get("items") or [])
    elif op == "resume_key":
        service.save_resume(str(body.get("runId") or ""), str(body.get("threadId") or ""), resume_key=str(body.get("resumeKey") or ""))
    elif op == "resume_context":
        service.save_resume(str(body.get("runId") or ""), str(body.get("threadId") or ""), context=body.get("context"))
    elif op == "resume_clear":
        service.clear_resume(str(body.get("runId") or ""))
    elif op == "rename_thread":
        service.rename_thread(str(body.get("threadId") or ""), str(body.get("title") or ""))
    else:
        return _json({"error": f"unknown ingest op: {op}"}, 422)
    return _json({"ok": True})


def _view_delete() -> flask.Response:
    payload = http.token_payload(gate=config.configured())
    op = str(payload.get("op") or "")
    if op == "item":
        service.delete_item(str(payload.get("id") or ""))
    elif op == "run":
        service.delete_run_data(str(payload.get("id") or ""))
    elif op == "thread":
        service.delete_thread(str(payload.get("id") or ""))
    elif op == "source":
        service.delete_source(str(payload.get("url") or ""))
    elif op == "reset":
        service.reset()
    else:
        return _json({"error": f"unknown delete op: {op}"}, 422)
    return _json({"ok": True})


def capability() -> dict[str, t.Any] | None:
    """The page-data ``knowledge`` payload: the HMAC token is the only
    value the client needs (the store itself lives on the server)."""
    if not config.configured():
        return None
    return {"tk": security.issue_token()}


def install(app: flask.Flask) -> None:
    if not config.configured():
        return
    app.add_url_rule("/zjsearch/knowledge/health", "zjsearch_knowledge_health", _view_health, methods=["GET"])
    app.add_url_rule("/zjsearch/knowledge/list", "zjsearch_knowledge_list", _view_list, methods=["POST"])
    app.add_url_rule("/zjsearch/knowledge/search", "zjsearch_knowledge_search", _view_search, methods=["POST"])
    app.add_url_rule("/zjsearch/knowledge/recall", "zjsearch_knowledge_recall", _view_recall, methods=["POST"])
    app.add_url_rule("/zjsearch/knowledge/ingest", "zjsearch_knowledge_ingest", _view_ingest, methods=["POST"])
    app.add_url_rule("/zjsearch/knowledge/delete", "zjsearch_knowledge_delete", _view_delete, methods=["POST"])