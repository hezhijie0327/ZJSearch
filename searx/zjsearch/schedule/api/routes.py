# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The scheduled tasks' HTTP surface: ``/api/v1/schedules``.

Same anti-patterns as every other ``/api/v1`` module: the shared HMAC
page-data token gate (``apikit.require_token``), account scoping from
the request context, the uniform JSON shape, and 404/422/409 through
``apikit.api_error``.  A task is one AI research run on a cron clock;
the run history carries the thread link to the standard AI thread.
"""

from __future__ import annotations

import json
import typing as t

import flask

from searx.extended_types import sxng_request
from searx.zjsearch import apikit
from searx.zjsearch.ai.core import security
from searx.zjsearch.schedule import config as schedule_config
from searx.zjsearch.schedule import cron, repo, worker
from searx.zjsearch.store.core import db

_MAX_NAME = 80
_MAX_PROMPT = 4000
_MAX_CRON = 100
_MAX_TZ = 64
_DEFAULT_RUNS = 30


def _gate() -> dict[str, t.Any]:
    return apikit.require_token(schedule_config.available())


def _account() -> str:
    return db.current_account()


def _validate_name(raw: t.Any) -> str:
    name = str(raw or "").strip()
    if not name:
        apikit.api_error(422, "task name is required")
    if len(name) > _MAX_NAME:
        apikit.api_error(422, f"task name is too long (max {_MAX_NAME})")
    return name


def _validate_cron(raw: t.Any) -> str:
    expr = " ".join(str(raw or "").strip().split())
    if not expr:
        apikit.api_error(422, "cron is required")
    if len(expr) > _MAX_CRON:
        apikit.api_error(422, "cron is too long")
    try:
        cron.parse(expr)
    except cron.CronError as exc:
        apikit.api_error(422, str(exc))
    return expr


def _validate_timezone(raw: t.Any) -> str:
    value = str(raw or "").strip()
    if not value:
        apikit.api_error(422, "timezone is required")
    if len(value) > _MAX_TZ:
        apikit.api_error(422, "timezone is too long")
    try:
        return cron.validate_timezone(value)
    except cron.CronError as exc:
        apikit.api_error(422, str(exc))
    return value


def _validate_spec(raw: t.Any) -> dict[str, t.Any]:
    spec = raw if isinstance(raw, dict) else {}
    q = str(spec.get("q") or "").strip()
    if not q:
        apikit.api_error(422, "task prompt is required")
    if len(q) > _MAX_PROMPT:
        apikit.api_error(422, f"task prompt is too long (max {_MAX_PROMPT})")
    mode = str(spec.get("mode") or "balanced").strip().lower()
    if mode not in schedule_config.MODES:
        mode = "balanced"
    lang = str(spec.get("lang") or "zh-CN").strip()[:16] or "zh-CN"
    return {"q": q, "mode": mode, "lang": lang}


def _next_ms(expr: str, tz_name: str, enabled: bool, now: float) -> tuple[float | None, list[float]]:
    if not enabled:
        return None, []
    try:
        runs = cron.next_runs(expr, tz_name, now / 1000.0, count=3)
    except cron.CronError as exc:
        apikit.api_error(422, str(exc))
        return None, []
    if not runs:
        apikit.api_error(422, "cron has no matching run time")
    return (cron.ms_of_epoch(runs[0]) if runs else None), [cron.ms_of_epoch(run) or 0.0 for run in runs]


def _view_list() -> flask.Response:
    _gate()
    schedules = repo.list_schedules(_account())
    return apikit.json({"schedules": schedules})


def _view_create() -> flask.Response:
    payload = _gate()
    account = _account()
    if repo.count_schedules(account) >= schedule_config.max_per_account():
        apikit.api_error(422, f"at most {schedule_config.max_per_account()} scheduled tasks per account")
    name = _validate_name(payload.get("name"))
    kind = str(payload.get("kind") or "ai").strip().lower() or "ai"
    if kind != "ai":
        apikit.api_error(422, "unsupported task kind")
    expr = _validate_cron(payload.get("cron"))
    tz_name = _validate_timezone(payload.get("timezone"))
    spec = _validate_spec(payload.get("spec"))
    enabled = bool(payload.get("enabled", True))
    now = repo.now_ms()
    next_run_at, preview = _next_ms(expr, tz_name, enabled, now)
    created = repo.create_schedule(
        account,
        name=name,
        kind=kind,
        cron_expr=expr,
        timezone=tz_name,
        spec=spec,
        enabled=enabled,
        next_run_at=next_run_at,
    )
    worker.wake()
    return apikit.json({"schedule": created, "nextRuns": preview})


def _view_update(schedule_id: str) -> flask.Response:
    payload = _gate()
    account = _account()
    current = repo.get_schedule(account, schedule_id)
    if current is None:
        apikit.api_error(404, "schedule not found")
    fields: dict[str, t.Any] = {}
    if "name" in payload:
        fields["name"] = _validate_name(payload.get("name"))
    if "cron" in payload:
        fields["cron"] = _validate_cron(payload.get("cron"))
    if "timezone" in payload:
        fields["timezone"] = _validate_timezone(payload.get("timezone"))
    if "spec" in payload:
        fields["spec_json"] = json.dumps(_validate_spec(payload.get("spec")), ensure_ascii=False)
    if "enabled" in payload:
        fields["enabled"] = 1 if payload.get("enabled") else 0
    expr = str(fields.get("cron", current["cron"]))
    tz_name = str(fields.get("timezone", current["timezone"]))
    enabled = bool(fields["enabled"]) if "enabled" in fields else bool(current["enabled"])
    preview: list[float] = []
    schedule_changed = any(key in fields for key in ("cron", "timezone", "enabled"))
    if schedule_changed or current["nextRunAt"] is None:
        next_run_at, preview = _next_ms(expr, tz_name, enabled, repo.now_ms())
        fields["next_run_at"] = next_run_at
    updated = repo.update_schedule_field(account, schedule_id, fields)
    if updated is None:
        apikit.api_error(404, "schedule not found")
    worker.wake()
    return apikit.json({"schedule": updated, "nextRuns": preview})


def _view_delete(schedule_id: str) -> flask.Response:
    _gate()
    if not repo.delete_schedule(_account(), schedule_id):
        apikit.api_error(404, "schedule not found")
    worker.wake()
    return apikit.json({"ok": True})


def _view_runs(schedule_id: str) -> flask.Response:
    _gate()
    account = _account()
    if repo.get_schedule(account, schedule_id) is None:
        apikit.api_error(404, "schedule not found")
    try:
        limit = int(sxng_request.args.get("limit") or _DEFAULT_RUNS)
    except (TypeError, ValueError):
        limit = _DEFAULT_RUNS
    runs = repo.list_runs(account, schedule_id, limit)
    return apikit.json({"runs": runs})


def _view_trigger(schedule_id: str) -> flask.Response:
    _gate()
    account = _account()
    schedule = repo.get_schedule(account, schedule_id)
    if schedule is None:
        apikit.api_error(404, "schedule not found")
    try:
        run = worker.trigger_now(account, schedule)
    except worker.BusyError as exc:
        apikit.api_error(409, str(exc))
        return apikit.json({})
    return apikit.json({"run": run})


def _view_preview() -> flask.Response:
    payload = _gate()
    expr = _validate_cron(payload.get("cron"))
    tz_name = _validate_timezone(payload.get("timezone"))
    try:
        runs = cron.next_runs(expr, tz_name, repo.now_ms() / 1000.0, count=3)
    except cron.CronError as exc:
        apikit.api_error(422, str(exc))
        return apikit.json({})
    if not runs:
        apikit.api_error(422, "cron has no matching run time")
    return apikit.json({"nextRuns": [cron.ms_of_epoch(run) or 0.0 for run in runs]})


def capability() -> dict[str, t.Any] | None:
    """The page-data ``schedule`` payload: the HMAC token + the research
    modes the form may offer; ``None`` hides the tab."""
    if not schedule_config.available():
        return None
    return {"tk": security.issue_token(), "modes": list(schedule_config.MODES)}


def install(app: flask.Flask) -> None:
    if not schedule_config.available():
        return
    app.add_url_rule(apikit.rule("/schedules"), "zjsearch_schedules", _view_list, methods=["GET"])
    app.add_url_rule(apikit.rule("/schedules"), "zjsearch_schedule_create", _view_create, methods=["POST"])
    app.add_url_rule(apikit.rule("/schedules/preview"), "zjsearch_schedule_preview", _view_preview, methods=["POST"])
    app.add_url_rule(
        apikit.rule("/schedules/<schedule_id>"), "zjsearch_schedule_update", _view_update, methods=["PATCH"]
    )
    app.add_url_rule(
        apikit.rule("/schedules/<schedule_id>"), "zjsearch_schedule_delete", _view_delete, methods=["DELETE"]
    )
    app.add_url_rule(
        apikit.rule("/schedules/<schedule_id>/runs"), "zjsearch_schedule_runs", _view_runs, methods=["GET"]
    )
    app.add_url_rule(
        apikit.rule("/schedules/<schedule_id>/runs"), "zjsearch_schedule_trigger", _view_trigger, methods=["POST"]
    )
