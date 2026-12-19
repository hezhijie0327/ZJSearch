# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The instance's admin surface (``/api/v1/accounts``, ``/api/v1/stats``).

Storage is a SERVER resource: every account's footprint is visible to an
admin and every account is wipeable -- the shared anonymous one and the
admin's own included (the admin is the max permission).  The engine metrics
are the whole INSTANCE's numbers, so everybody reads them and only an admin
resets them.

``DELETE /api/v1/stats`` wipes the persisted engine-metric rows in the
server store's SQLite database (``searx.zjsearch.engine_stats.reset()``:
the counters, histograms and the recorded engine errors; the configured
keys are re-created so the next search is ready) -- the admin route is
the only reset: the numbers persist across restarts and aggregate every
worker's traffic.

Every answer composes :mod:`searx.zjsearch.apikit` (the ONE response shape
and permission lane).
"""

from __future__ import annotations

import flask

from searx.zjsearch import apikit


def stats_view() -> flask.Response:
    """``GET /api/v1/stats`` -- the statistics page's payload as JSON (the
    stats drawer renders it exactly like the page-data it used to scrape
    from the retired HTML shell)."""
    import searx.webapp as upstream  # pylint: disable=import-outside-toplevel

    from searx.zjsearch.page_payload import payload_of  # pylint: disable=import-outside-toplevel

    return apikit.json(payload_of(upstream.stats))


def stats_reset() -> flask.Response:
    """ADMIN: zero the instance's engine metrics (the persisted SQL rows,
    then the configured keys come back for the next search)."""
    apikit.require_admin()
    from searx.zjsearch import engine_stats  # pylint: disable=import-outside-toplevel

    engine_stats.reset()
    return apikit.json({"ok": True})


def accounts_list() -> flask.Response:
    """ADMIN: every account's storage footprint, the anonymous one included."""
    apikit.require_admin()
    from searx.zjsearch.store.services import reads as store_reads  # pylint: disable=import-outside-toplevel

    return apikit.json({"accounts": store_reads.admin_account_usage()})


def account_delete(account: str) -> flask.Response:
    """ADMIN: drop ONE account's every row, index doc, attachment file and
    identity furniture (keys / preferences / unclaimed uploads)."""
    apikit.require_admin()
    target = (account or "").strip()
    if not target:
        apikit.api_error(422, "account required")
    from searx.zjsearch.store.services import writes as store_writes  # pylint: disable=import-outside-toplevel

    files = store_writes.reset_account_data(target)
    return apikit.json({"ok": True, "files": files})


def install(app: flask.Flask) -> None:
    app.add_url_rule(apikit.rule("/stats"), "zjs_stats", stats_view, methods=["GET"])
    app.add_url_rule(apikit.rule("/stats"), "zjs_stats_reset", stats_reset, methods=["DELETE"])
    app.add_url_rule(apikit.rule("/accounts"), "zjs_accounts", accounts_list, methods=["GET"])
    app.add_url_rule(apikit.rule("/accounts/<account>"), "zjs_account_delete", account_delete, methods=["DELETE"])
