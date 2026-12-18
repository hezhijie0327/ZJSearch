# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Persistence for scheduled tasks: ``schedules`` / ``schedule_runs``.

Same store rules as the rest of the library: every row is keyed on
``account_id``, writes ride ``db.write_tx`` (the process-wide write lock +
SQLite transaction), timestamps are epoch milliseconds.  The due claim is
a compare-and-swap on ``next_run_at`` so two processes (reloader overlap)
cannot both fire the same occurrence.
"""

from __future__ import annotations

import json
import time
import typing as t
import uuid

from searx.zjsearch.schedule import config as schedule_config
from searx.zjsearch.schedule import cron
from searx.zjsearch.store.core import db

RUN_STATUSES = ("running", "done", "awaiting", "error", "skipped")


def now_ms() -> float:
    return float(int(time.time() * 1000))


def _parse_json(value: t.Any, fallback: t.Any) -> t.Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _schedule_json(row) -> dict[str, t.Any]:
    return {
        "id": str(row["id"]),
        "name": str(row["name"] or ""),
        "kind": str(row["kind"] or "ai"),
        "enabled": bool(row["enabled"]),
        "cron": str(row["cron"] or ""),
        "timezone": str(row["timezone"] or "UTC"),
        "spec": _parse_json(row["spec_json"], {}),
        "nextRunAt": row["next_run_at"],
        "lastRunAt": row["last_run_at"],
        "lastStatus": str(row["last_status"] or ""),
        "created": float(row["created"] or 0),
        "updated": float(row["updated"] or 0),
    }


def _run_json(row) -> dict[str, t.Any]:
    return {
        "id": str(row["id"]),
        "scheduleId": str(row["schedule_id"]),
        "trigger": str(row["trigger"] or "cron"),
        "scheduledFor": row["scheduled_for"],
        "startedAt": float(row["started_at"] or 0),
        "finishedAt": row["finished_at"],
        "status": str(row["status"] or "running"),
        "threadId": row["thread_id"] or None,
        "runId": row["run_id"] or None,
        "summary": str(row["summary"] or ""),
        "detail": _parse_json(row["detail_json"], {}),
    }


def list_schedules(account: str) -> list[dict[str, t.Any]]:
    rows = db.read("SELECT * FROM schedules WHERE account_id = ? ORDER BY created DESC", (account,))
    schedules = []
    for row in rows:
        item = _schedule_json(row)
        latest = latest_run(account, item["id"])
        item["latestRun"] = latest
        schedules.append(item)
    return schedules


def get_schedule(account: str, schedule_id: str) -> dict[str, t.Any] | None:
    row = db.read_one("SELECT * FROM schedules WHERE account_id = ? AND id = ?", (account, schedule_id))
    if row is None:
        return None
    item = _schedule_json(row)
    item["latestRun"] = latest_run(account, schedule_id)
    return item


def count_schedules(account: str) -> int:
    row = db.read_one("SELECT COUNT(*) AS n FROM schedules WHERE account_id = ?", (account,))
    return int(row["n"] or 0) if row is not None else 0


def create_schedule(
    account: str,
    *,
    name: str,
    kind: str,
    cron_expr: str,
    timezone: str,
    spec: dict[str, t.Any],
    enabled: bool,
    next_run_at: float | None,
) -> dict[str, t.Any]:
    schedule_id = str(uuid.uuid4())
    now = now_ms()
    with db.write_tx() as conn:
        conn.execute(
            """INSERT INTO schedules
               (account_id, id, name, kind, enabled, cron, timezone, spec_json, next_run_at, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                account,
                schedule_id,
                name,
                kind,
                1 if enabled else 0,
                cron_expr,
                timezone,
                json.dumps(spec, ensure_ascii=False),
                next_run_at,
                now,
                now,
            ),
        )
    return get_schedule(account, schedule_id) or {}


def update_schedule_field(account: str, schedule_id: str, fields: dict[str, t.Any]) -> dict[str, t.Any] | None:
    """Patch one schedule row: the caller passes already-validated column
    names/values (``name`` / ``enabled`` / ``cron`` / ``timezone`` /
    ``spec_json`` / ``next_run_at``).  Returns the fresh row or None when
    the schedule does not exist under this account."""
    allowed = {"name", "enabled", "cron", "timezone", "spec_json", "next_run_at"}
    assignments = {key: value for key, value in fields.items() if key in allowed}
    if not assignments:
        return get_schedule(account, schedule_id)
    assignments["updated"] = now_ms()
    columns = ", ".join(f"{key} = ?" for key in assignments)
    values = [*assignments.values(), account, schedule_id]
    with db.write_tx() as conn:
        cursor = conn.execute(
            f"UPDATE schedules SET {columns} WHERE account_id = ? AND id = ?",  # noqa: S608 - key set is allowlisted
            values,
        )  # pylint: disable=consider-using-f-string
        if cursor.rowcount < 1:
            return None
    return get_schedule(account, schedule_id)


def delete_schedule(account: str, schedule_id: str) -> bool:
    with db.write_tx() as conn:
        cursor = conn.execute("DELETE FROM schedules WHERE account_id = ? AND id = ?", (account, schedule_id))
        conn.execute("DELETE FROM schedule_runs WHERE account_id = ? AND schedule_id = ?", (account, schedule_id))
        return cursor.rowcount >= 1


def claim_due(now: float, grace_ms: float) -> list[dict[str, t.Any]]:
    """Atomically claim every enabled schedule whose ``next_run_at`` has
    arrived: advance ``next_run_at`` to the next future occurrence and
    return the claimed rows.  The conditional UPDATE is the cross-process
    guard; the transaction keeps the read+write atomic."""
    claimed: list[dict[str, t.Any]] = []
    with db.write_tx() as conn:
        rows = conn.execute(
            """SELECT * FROM schedules
               WHERE enabled = 1 AND next_run_at IS NOT NULL AND next_run_at <= ?
               ORDER BY next_run_at ASC""",
            (now,),
        ).fetchall()
        for row in rows:
            account = str(row["account_id"])
            schedule_id = str(row["id"])
            old = row["next_run_at"]
            try:
                nxt = cron.next_after(
                    str(row["cron"] or ""), str(row["timezone"] or "UTC"), max(now, float(old)) / 1000.0
                )
            except cron.CronError:
                nxt = None
            next_ms = cron.ms_of_epoch(nxt)
            cursor = conn.execute(
                """UPDATE schedules SET next_run_at = ?
                   WHERE account_id = ? AND id = ? AND next_run_at = ?""",
                (next_ms, account, schedule_id, old),
            )
            if cursor.rowcount != 1:
                continue
            schedule = _schedule_json(row)
            claimed.append(
                {
                    "account": account,
                    "schedule": schedule,
                    "scheduledFor": float(old),
                    "stale": (now - float(old)) > grace_ms,
                }
            )
    return claimed


def has_running(account: str, schedule_id: str) -> bool:
    row = db.read_one(
        "SELECT 1 AS hit FROM schedule_runs WHERE account_id = ? AND schedule_id = ? AND status = 'running' LIMIT 1",
        (account, schedule_id),
    )
    return row is not None


def create_run(
    account: str,
    schedule_id: str,
    *,
    trigger: str,
    scheduled_for: float | None,
    status: str = "running",
    summary: str = "",
    thread_id: str | None = None,
) -> dict[str, t.Any]:
    run_id = str(uuid.uuid4())
    now = now_ms()
    with db.write_tx() as conn:
        conn.execute(
            """INSERT INTO schedule_runs
               (account_id, id, schedule_id, trigger, scheduled_for, started_at, finished_at,
                status, thread_id, summary)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                account,
                run_id,
                schedule_id,
                trigger,
                scheduled_for,
                now,
                now if status != "running" else None,
                status,
                thread_id,
                summary,
            ),
        )
    row = db.read_one("SELECT * FROM schedule_runs WHERE account_id = ? AND id = ?", (account, run_id))
    return _run_json(row) if row is not None else {}


def finish_run(
    account: str,
    run_id: str,
    *,
    status: str,
    thread_id: str | None = None,
    ai_run_id: str | None = None,
    summary: str = "",
    detail: dict[str, t.Any] | None = None,
) -> None:
    now = now_ms()
    schedule_id = ""
    with db.write_tx() as conn:
        row = conn.execute(
            "SELECT schedule_id, started_at FROM schedule_runs WHERE account_id = ? AND id = ?", (account, run_id)
        ).fetchone()
        if row is None:
            return
        schedule_id = str(row["schedule_id"])
        conn.execute(
            """UPDATE schedule_runs
               SET finished_at = ?, status = ?, thread_id = ?,
                   run_id = ?, summary = ?, detail_json = ?
               WHERE account_id = ? AND id = ?""",
            (
                now,
                status,
                thread_id,
                ai_run_id,
                summary[:1000],
                json.dumps(detail or {}, ensure_ascii=False),
                account,
                run_id,
            ),
        )
        conn.execute(
            "UPDATE schedules SET last_run_at = ?, last_status = ? WHERE account_id = ? AND id = ?",
            (float(row["started_at"] or now), status, account, schedule_id),
        )
    if schedule_id:
        prune_runs(account, schedule_id, schedule_config.run_history_keep())


def list_runs(account: str, schedule_id: str, limit: int = 30) -> list[dict[str, t.Any]]:
    rows = db.read(
        """SELECT * FROM schedule_runs WHERE account_id = ? AND schedule_id = ?
           ORDER BY started_at DESC, rowid DESC LIMIT ?""",
        (account, schedule_id, max(1, min(limit, 200))),
    )
    return [_run_json(row) for row in rows]


def latest_run(account: str, schedule_id: str) -> dict[str, t.Any] | None:
    row = db.read_one(
        """SELECT * FROM schedule_runs WHERE account_id = ? AND schedule_id = ?
           ORDER BY started_at DESC, rowid DESC LIMIT 1""",
        (account, schedule_id),
    )
    return _run_json(row) if row is not None else None


def prune_runs(account: str, schedule_id: str, keep: int = 30) -> None:
    with db.write_tx() as conn:
        conn.execute(
            """DELETE FROM schedule_runs WHERE account_id = ? AND schedule_id = ? AND id NOT IN (
                   SELECT id FROM schedule_runs WHERE account_id = ? AND schedule_id = ?
                   ORDER BY started_at DESC, rowid DESC LIMIT ?
               )""",
            (account, schedule_id, account, schedule_id, max(1, keep)),
        )


def fail_stale_runs(reason: str = "interrupted by server restart") -> int:
    """A schedule run that was ``running`` when the process died can never
    settle; mark it error on the next boot."""
    now = now_ms()
    with db.write_tx() as conn:
        cursor = conn.execute(
            """UPDATE schedule_runs SET status = 'error', finished_at = ?, summary = ?
               WHERE status = 'running'""",
            (now, reason),
        )
        return cursor.rowcount


def next_due_at() -> float | None:
    row = db.read_one("SELECT MIN(next_run_at) AS due FROM schedules WHERE enabled = 1 AND next_run_at IS NOT NULL")
    due = row["due"] if row is not None else None
    return float(due) if due is not None else None
