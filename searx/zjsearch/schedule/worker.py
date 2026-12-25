# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The in-process schedule worker: one daemon tick thread plus bounded
daemon job threads.

Single-writer deployment by design (the store + zvec already require one
granian worker).  The due claim is an atomic compare-and-swap on
``next_run_at`` in SQLite, so a reloader overlap or a second process
cannot execute the same occurrence twice.  Each claimed occurrence runs
under the task owner's account context (``run_as``); a task whose previous
run is still ``running`` is skipped rather than stacked, and a global slot
semaphore bounds concurrent runs (an exhausted slot records the occurrence
as skipped rather than piling work up).  Job threads are daemons like the
run drivers, so process shutdown never blocks on a streaming research run.
"""

from __future__ import annotations

import logging
import threading
import typing as t
import uuid

from searx.zjsearch.auth import service as auth_service
from searx.zjsearch.store.core import db
from searx.zjsearch.schedule import config as schedule_config
from searx.zjsearch.schedule import repo, runner

logger = logging.getLogger(__name__)

_TICK_CAP_SECONDS = 30.0
_DISPATCH_LOCK = threading.Lock()
_WAKE = threading.Event()

_LOCK = threading.Lock()
_THREAD: threading.Thread | None = None
_SLOTS: threading.BoundedSemaphore | None = None
_APP: t.Any = None


class BusyError(RuntimeError):
    """A manual run was requested while this task already has one active."""


def _submit(account: str, schedule: dict[str, t.Any], run: dict[str, t.Any], thread_id: str) -> None:
    slots = _SLOTS
    if slots is None or not slots.acquire(blocking=False):  # pylint: disable=consider-using-with
        try:
            repo.finish_run(account, str(run["id"]), status="skipped", summary="no free worker slot")
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch schedule: failed to skip a saturated run", exc_info=True)
        return

    def job() -> None:
        try:
            auth_service.run_as(account, lambda: runner.execute(_APP, account, schedule, run, thread_id))
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch schedule job crashed", exc_info=True)
            try:
                repo.finish_run(account, str(run["id"]), status="error", summary="execution failed")
            except Exception:  # pylint: disable=broad-exception-caught
                logger.warning("zjsearch schedule: failed to record a crashed run", exc_info=True)
        finally:
            slots.release()

    threading.Thread(target=job, daemon=True, name="zjsearch-schedule-job").start()


def _dispatch(
    account: str, schedule: dict[str, t.Any], *, trigger: str, scheduled_for: float | None
) -> dict[str, t.Any]:
    thread_id = str(uuid.uuid4())
    run = repo.create_run(
        account,
        str(schedule["id"]),
        trigger=trigger,
        scheduled_for=scheduled_for,
        thread_id=thread_id,
    )
    _submit(account, schedule, run, thread_id)
    return run


def _tick() -> None:
    now = repo.now_ms()
    grace_ms = float(schedule_config.misfire_grace_seconds()) * 1000.0
    claimed = repo.claim_due(now, grace_ms)
    for item in claimed:
        account = str(item["account"])
        schedule = item["schedule"]
        schedule_id = str(schedule["id"])
        scheduled_for = item["scheduledFor"]
        try:
            with _DISPATCH_LOCK:
                if item["stale"]:
                    repo.create_run(
                        account,
                        schedule_id,
                        trigger="cron",
                        scheduled_for=scheduled_for,
                        status="skipped",
                        summary="missed window passed",
                    )
                    continue
                if repo.has_running(account, schedule_id):
                    repo.create_run(
                        account,
                        schedule_id,
                        trigger="cron",
                        scheduled_for=scheduled_for,
                        status="skipped",
                        summary="previous run still active",
                    )
                    continue
                _dispatch(account, schedule, trigger="cron", scheduled_for=scheduled_for)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch schedule: tick dispatch failed", exc_info=True)


def _loop() -> None:
    while True:
        try:
            _tick()
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch schedule: tick failed", exc_info=True)
        wait = _TICK_CAP_SECONDS
        try:
            due = repo.next_due_at()
        except Exception:  # pylint: disable=broad-exception-caught
            due = None
        if due is not None:
            wait = max(1.0, min(_TICK_CAP_SECONDS, (due - repo.now_ms()) / 1000.0))
        _WAKE.wait(wait)
        _WAKE.clear()


def wake() -> None:
    """Re-evaluate the wait: called after a schedule is created/edited."""
    _WAKE.set()


def ensure_started(app: t.Any) -> bool:
    """Start the worker once per process (idempotent).  Returns whether
    the feature is available and the worker is alive."""
    global _APP, _SLOTS, _THREAD  # pylint: disable=global-statement
    with _LOCK:
        _APP = app
        if _THREAD is not None and _THREAD.is_alive():
            return True
        if not schedule_config.available():
            return False
        try:
            repo.fail_stale_runs()
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch schedule: stale run recovery failed", exc_info=True)
        _SLOTS = threading.BoundedSemaphore(schedule_config.max_workers())
        _THREAD = threading.Thread(target=_loop, daemon=True, name="zjsearch-scheduler")
        _THREAD.start()
        return True


def mark_thread_settled(account: str, thread_id: str, status: str) -> None:
    """The boot-time auto-resume's write-back: a scheduled task's run died
    with the process and the resume re-drove it -- its ``running``
    schedule_runs row must follow the settle, or the every-tick guard
    would keep skipping the task as still running."""
    with db.write_tx() as tx:
        tx.execute(
            "UPDATE schedule_runs SET status = ?, finished_at = ?"
            " WHERE account_id = ? AND thread_id = ? AND status = 'running'",
            (str(status or "error"), repo.now_ms(), account, thread_id),
        )


def trigger_now(account: str, schedule: dict[str, t.Any]) -> dict[str, t.Any]:
    """Run a task immediately (the manual trigger).  Raises ``BusyError``
    when the task already has an active run."""
    with _DISPATCH_LOCK:
        if repo.has_running(account, str(schedule["id"])):
            raise BusyError("a run is already in progress")
        run = _dispatch(account, schedule, trigger="manual", scheduled_for=None)
    wake()
    return run
