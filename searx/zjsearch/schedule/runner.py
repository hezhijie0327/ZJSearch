# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Executing one scheduled AI research task.

The scheduled task IS an AI search run: the runner builds the same POST
payload a browser would send to ``POST /api/v1/runs`` and drives it
in-process through the Flask test client (account session cookie in OIDC
mode + the HMAC page-data token), consuming the NDJSON stream until the
``settle`` event.  The full request pipeline -- upstream preferences,
plugins, the run driver thread, projection into threads / runs /
run_events -- runs unchanged, so the result lands as a standard AI thread
in the library and ``/thread/<id>``.

A task that runs unattended skips the clarify gate (``clarify_state:
skipped``) and pulls the account's server-side recall material
(``live_recall: true``).  A run that still parks ``awaiting`` (ask_user,
a paid-engine confirmation) is recorded as such and linked for the user
to continue by hand.
"""

from __future__ import annotations

import json
import logging
import typing as t
import uuid

from searx.zjsearch import apikit
from searx.zjsearch.ai.core import security
from searx.zjsearch.auth import service as auth_service
from searx.zjsearch.schedule import repo
from searx.zjsearch.store.core import db

logger = logging.getLogger(__name__)

_INTERNAL_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) ZJSearch-Scheduler/1.0"
_INTERNAL_ACCEPT = "application/x-ndjson, application/json;q=0.5"


def build_payload(schedule: dict[str, t.Any], thread_id: str) -> dict[str, t.Any]:
    """The internal ``/api/v1/runs`` body for one task occurrence (the
    run's own prompt carries today's date; the task zone only anchors the
    cron schedule and the run's timezone hint)."""
    spec = schedule.get("spec") if isinstance(schedule.get("spec"), dict) else {}
    q = str(spec.get("q") or "").strip()
    if not q:
        raise ValueError("the task prompt is empty")
    tz_name = str(schedule.get("timezone") or "UTC")
    mode = str(spec.get("mode") or "balanced").strip().lower()
    payload: dict[str, t.Any] = {
        "tk": security.issue_token(),
        "q": q,
        "thread": thread_id,
        "run_no": 1,
        "lang": str(spec.get("lang") or "zh-CN")[:16],
        "timezone": tz_name,
        "clarify_state": "skipped",
        "live_recall": True,
    }
    if mode == "report":
        payload["mode"] = "deep"
        payload["report"] = True
    elif mode == "deck":
        payload["mode"] = "deep"
        payload["deck"] = True
    else:
        payload["mode"] = mode if mode in ("speed", "balanced", "deep") else "balanced"
    return payload


def _thread_summary(account: str, thread_id: str, fallback: str) -> str:
    row = db.read_one("SELECT title, preview FROM threads WHERE account_id = ? AND id = ?", (account, thread_id))
    if row is not None:
        title = str(row["title"] or "").strip()
        preview = str(row["preview"] or "").strip()
        if title:
            return title[:500]
        if preview:
            return preview[:500]
    return fallback[:500]


def _admit(client: t.Any, payload: dict[str, t.Any], headers: dict[str, str]) -> tuple[str, str]:
    """POST the payload to the app's own ``/api/v1/runs``: the run key of
    the admitted run, or the error detail (``(run_key, problem)``)."""
    response = client.post(apikit.rule("/runs"), json=payload, headers=headers)
    body = response.get_data(as_text=True).strip()[:300]
    if response.status_code != 202:
        return "", body or f"the admission answered HTTP {response.status_code}"
    try:
        run_key = str((json.loads(body) or {}).get("run_key") or "")
    except ValueError:
        run_key = ""
    return (run_key, "") if run_key else ("", "the admission carried no run key")


def _invoke(
    app: t.Any, account: str, payload: dict[str, t.Any]
) -> tuple[str, str]:  # pylint: disable=too-many-branches
    """POST the payload to the app's own ``/api/v1/runs`` (the admission:
    ``202`` + the run key), then read the run's NDJSON stream off the
    attach endpoint: ``(settle_status, error_detail)``."""
    client = app.test_client()
    if auth_service.mode() == "oidc":
        client.set_cookie(key=auth_service.SESSION_COOKIE, value=auth_service.issue_session(account))
    headers = {
        "User-Agent": _INTERNAL_UA,
        "Accept": _INTERNAL_ACCEPT,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    run_key, problem = _admit(client, payload, headers)
    try:
        if not run_key:
            return "error", problem
        response = client.post(
            apikit.rule(f"/runs/{run_key}/stream"),
            json={"tk": payload.get("tk"), "run_key": run_key, "after_seq": 0},
            headers=headers,
        )
        if response.status_code != 200:
            body = response.get_data(as_text=True).strip()[:300]
            return "error", body or f"internal request answered HTTP {response.status_code}"
        settle_status: str | None = None
        error_detail = ""
        buffer = ""
        for chunk in response.response:
            text = chunk.decode("utf-8", "replace") if isinstance(chunk, bytes) else str(chunk)
            buffer += text
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("e") == "settle":
                    settle_status = str(event.get("status") or "done")
                    if settle_status == "error":
                        error_detail = str(event.get("halt_reason") or event.get("halt") or "run settled error")
        if settle_status is None:
            return "error", "the run stream ended without a settle event"
        if settle_status not in ("done", "awaiting", "error"):
            return "error", f"unexpected settle status {settle_status!r}"
        return settle_status, error_detail
    finally:
        response.close()


def execute(
    app: t.Any, account: str, schedule: dict[str, t.Any], run: dict[str, t.Any], thread_id: str | None = None
) -> None:
    """Run one scheduled task occurrence and write its run record."""
    run_id = str(run["id"])
    thread_id = str(thread_id or run.get("threadId") or uuid.uuid4())
    try:
        payload = build_payload(schedule, thread_id)
    except ValueError as exc:
        repo.finish_run(account, run_id, status="error", summary=str(exc), detail={"error": str(exc)})
        return
    try:
        status, detail_error = _invoke(app, account, payload)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("zjsearch schedule run failed", exc_info=True)
        repo.finish_run(account, run_id, status="error", summary="execution failed", detail={"error": str(exc)[:300]})
        return
    # link the thread only when the run actually created it (a pre-run
    # rejection leaves no thread row behind)
    row = db.read_one("SELECT 1 AS hit FROM threads WHERE account_id = ? AND id = ?", (account, thread_id))
    has_thread = row is not None
    summary = (
        _thread_summary(account, thread_id, str(payload.get("q") or "")) if has_thread else detail_error or "run failed"
    )
    detail: dict[str, t.Any] = {}
    if detail_error:
        detail["error"] = detail_error[:500]
    repo.finish_run(
        account,
        run_id,
        status=status,
        thread_id=thread_id if has_thread else None,
        ai_run_id=f"{thread_id}:1" if has_thread else None,
        summary=summary,
        detail=detail,
    )
