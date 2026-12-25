# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The boot-time auto-resume (D5): a server restart kills every in-flight
run -- its driver thread lives on the process -- but the checkpoint makes
it continuable, and nothing was there to continue it.  After boot this
module finds the interrupted runs (status ``streaming`` + a checkpoint,
fresh enough to be worth real spend, under their ORIGINAL account),
re-admits them as CONTINUES through the store-backed resume-by-reference
loader, and reads each stream to its settle -- so a scheduled task's
``schedule_runs`` row follows the settle too.

A crash guard bounds the loop: one ``resume_attempts`` bump per admitted
attempt; a run that keeps dying on boot crosses the cap and stops being
a candidate (a poison checkpoint can never turn every boot into a spend
loop).  The feature gates off ``zjsearch.run.auto_resume`` (default ON).
"""

from __future__ import annotations

import json
import logging
import threading
import time
import typing as t

from searx.zjsearch.ai.core import config as ai_config
from searx.zjsearch.store import config as store_config
from searx.zjsearch.store.core import db
from searx.zjsearch.store.services import writes as store_writes

logger = logging.getLogger(__name__)

MAX_RUNS_PER_BOOT = 2
"""How many interrupted runs one boot re-drives (the newest first)."""

MAX_ATTEMPTS = 2
"""A run's resume-attempt cap: past it the checkpoint stops being a
candidate (the guard the migration's column exists for)."""

MAX_AGE_MS = 24 * 3600 * 1000
"""A run older than a day is NOT resurrected: boot spend goes to work
the user still cares about, not to a week-old interruption."""

BOOT_GRACE_S = 8.0
"""The wait before the boot thread resumes anything: the app finishes
binding, the engines load, the store settles -- then the continues go
out through the same in-process route a browser would hit."""


def auto_resume_enabled() -> bool:
    """The ``zjsearch.run.auto_resume`` gate (default ON): the store must
    also be configured -- no store, no checkpoints, nothing to resume."""
    if not store_config.configured() or not ai_config.zj_block("run").get("auto_resume", True):
        return False
    return True


def candidates(max_age_ms: int = MAX_AGE_MS) -> list[dict[str, t.Any]]:
    """The interrupted runs worth resurrecting, newest first: status
    ``streaming`` (the dead driver's row never settled), a checkpoint on
    file, under the attempt cap, within the age bound.  ALL accounts (the
    resume re-drives each run under its original identity)."""
    return db.read(
        "SELECT rr.account_id AS account_id, rr.run_id AS run_id, rr.thread_id AS thread_id,"
        " r.q AS q, r.mode AS mode, r.run_no AS run_no"
        " FROM run_resume rr JOIN runs r ON r.account_id = rr.account_id AND r.id = rr.run_id"
        " WHERE r.status = 'streaming' AND rr.resume_attempts < ? AND r.started_at >= ?"
        " ORDER BY r.started_at DESC LIMIT ?",
        (MAX_ATTEMPTS, time.time() * 1000 - max_age_ms, MAX_RUNS_PER_BOOT),
    )


def build_payload(candidate: dict[str, t.Any]) -> dict[str, t.Any]:
    """The continue body for one candidate: the run's OWN run slot (the
    timeline continues the stored ids) and shape (the stored mode maps
    back to the wire's deep+flag pair) plus the resume-by-reference
    address; the store loader fills everything else (the checkpoint, the
    sources, the outline, the write mark)."""
    mode = str(candidate.get("mode") or "balanced").strip().lower()
    payload: dict[str, t.Any] = {
        "q": str(candidate.get("q") or ""),
        "thread": str(candidate.get("thread_id") or ""),
        "run_no": int(candidate.get("run_no") or 1),
        "clarify_state": "answered",
        "clarifications": "",
        "resume_from": str(candidate.get("run_id") or ""),
    }
    if mode in ("report", "deck"):
        payload["mode"] = "deep"
        payload["report" if mode == "report" else "deck"] = True
    else:
        payload["mode"] = mode if mode in ("speed", "balanced", "deep") else "balanced"
    return payload


def drive(app: t.Any, candidate: dict[str, t.Any]) -> str:
    """One candidate's re-drive under its original account, in-process
    (the schedule runner's route pattern): admit the continue, read the
    stream to the settle, write the schedule row back when the thread
    belongs to a task.  Returns the settle status."""
    from searx.zjsearch import apikit  # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.core import security  # pylint: disable=import-outside-toplevel
    from searx.zjsearch.auth import service as auth_service  # pylint: disable=import-outside-toplevel

    account = str(candidate.get("account_id") or "anonymous")
    payload = build_payload(candidate)
    payload["tk"] = security.issue_token()

    def attempt() -> str:
        store_writes.bump_resume_attempts(str(candidate.get("run_id") or ""))
        client = app.test_client()
        if auth_service.mode() == "oidc":
            client.set_cookie(
                key=auth_service.SESSION_COOKIE,
                value=auth_service.issue_session(account),
            )
        response = client.post(apikit.rule("/runs"), json=payload)
        if response.status_code != 202:
            logger.warning(
                "zjsearch auto-resume: the admission failed on %s (%s)",
                candidate.get("run_id"),
                response.status_code,
            )
            return "error"
        try:
            run_key = str((json.loads(response.get_data(as_text=True)) or {}).get("run_key") or "")
        except ValueError:
            run_key = ""
        if not run_key:
            return "error"
        stream = client.post(
            apikit.rule(f"/runs/{run_key}/stream"),
            json={"tk": payload["tk"], "run_key": run_key, "after_seq": 0},
        )
        status = "error"
        if stream.status_code == 200:
            buffer = ""
            for chunk in stream.response:  # the test client's streamed body
                buffer += chunk.decode("utf-8", "replace") if isinstance(chunk, bytes) else str(chunk)
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if event.get("e") == "settle":
                        status = str(event.get("status") or "error")
        logger.info("zjsearch auto-resume: %s settled as %s", candidate.get("run_id"), status)
        # the schedule write-back: the auto-resumed run's thread may belong
        # to a task whose row still reads running (the tick guard would
        # skip the task forever otherwise); a thread outside the schedule
        # simply matches nothing
        try:
            from searx.zjsearch.schedule import worker as schedule_worker  # pylint: disable=import-outside-toplevel

            schedule_worker.mark_thread_settled(account, str(candidate.get("thread_id") or ""), status)
        except Exception:  # pylint: disable=broad-except
            logger.warning("zjsearch auto-resume: the schedule write-back failed", exc_info=True)
        return status

    return auth_service.run_as(account, attempt)


def install(app: t.Any) -> None:
    """The boot hook: one daemon thread gives the app its grace, then
    re-drives the interrupted runs sequentially (each run's stream read
    holds the thread for the run's whole wall time -- bounded by the
    run's own budgets)."""
    if not auto_resume_enabled():
        return

    def work() -> None:
        time.sleep(BOOT_GRACE_S)
        try:
            found = candidates()
        except Exception:  # pylint: disable=broad-except
            logger.warning("zjsearch auto-resume: the candidate query failed", exc_info=True)
            return
        if not found:
            return
        logger.info("zjsearch auto-resume: %d interrupted run(s) to re-drive", len(found))
        for candidate in found:
            try:
                drive(app, candidate)
            except Exception:  # pylint: disable=broad-except
                logger.warning(
                    "zjsearch auto-resume: the re-drive of %s failed",
                    candidate.get("run_id"),
                    exc_info=True,
                )

    threading.Thread(target=work, daemon=True, name="zjs-auto-resume").start()
