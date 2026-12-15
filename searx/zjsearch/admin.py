# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The instance's admin surface (``/api/v1/accounts``, ``/api/v1/stats``).

Storage is a SERVER resource: every account's footprint is visible to an
admin and every account is wipeable -- the shared anonymous one and the
admin's own included (the admin is the max permission).  The engine metrics
are the whole INSTANCE's numbers, so everybody reads them and only an admin
resets them.

``DELETE /api/v1/stats`` re-initializes the metric storages through the
public ``searx.metrics.initialize()`` (the configured keys come back with
it -- a bare ``clear()`` would delete them and the next search would raise)
and drops the recorded engine errors.
"""

from __future__ import annotations

import flask

from searx.zjsearch.auth import service


def _require_admin() -> bool:
    return service.is_admin(service.current_account())


def stats_view() -> flask.Response:
    """The instance's engine statistics as JSON (the /stats page's data)."""
    from searx.engines import engines  # pylint: disable=import-outside-toplevel
    from searx.metrics import (  # pylint: disable=import-outside-toplevel
        get_engine_errors,
        get_engines_stats,
        get_reliabilities,
    )

    names = list(engines)
    response = flask.jsonify(
        {
            "stats": get_engines_stats(names),
            "reliabilities": get_reliabilities(names),
            "errors": get_engine_errors(names),
        }
    )
    response.headers["Cache-Control"] = "no-cache"
    return response


def stats_reset() -> flask.Response:
    """ADMIN: zero the instance's engine metrics."""
    if not _require_admin():
        return flask.jsonify({"error": "admin only"}), 403
    from searx import get_setting, metrics  # pylint: disable=import-outside-toplevel
    from searx.engines import engines  # pylint: disable=import-outside-toplevel
    from searx.metrics import error_recorder  # pylint: disable=import-outside-toplevel

    # the boot-time call's twin: the configured keys come back with the
    # storages (a bare clear() would delete them and the next search
    # would raise on counter()/histogram())
    metrics.initialize(list(engines), bool(get_setting("general.enable_metrics")))
    error_recorder.errors_per_engines.clear()
    return flask.jsonify({"ok": True})


def accounts_list() -> flask.Response:
    """ADMIN: every account's storage footprint, the anonymous one included."""
    if not _require_admin():
        return flask.jsonify({"error": "admin only"}), 403
    from searx.zjsearch.store.services import reads as store_reads  # pylint: disable=import-outside-toplevel

    return flask.jsonify({"accounts": store_reads.admin_account_usage()})


def account_delete(account: str) -> flask.Response:
    """ADMIN: drop ONE account's every row, index doc and attachment file
    (the server's storage lever)."""
    if not _require_admin():
        return flask.jsonify({"error": "admin only"}), 403
    target = (account or "").strip()
    if not target:
        return flask.jsonify({"error": "account required"}), 422
    from searx.zjsearch.store.services import writes as store_writes  # pylint: disable=import-outside-toplevel

    files = store_writes.reset_account_data(target)
    return flask.jsonify({"ok": True, "files": files})


def install(app: flask.Flask) -> None:
    app.add_url_rule("/api/v1/stats", "zjs_stats", stats_view, methods=["GET"])
    app.add_url_rule("/api/v1/stats", "zjs_stats_reset", stats_reset, methods=["DELETE"])
    app.add_url_rule("/api/v1/accounts", "zjs_accounts", accounts_list, methods=["GET"])
    app.add_url_rule("/api/v1/accounts/<account>", "zjs_account_delete", account_delete, methods=["DELETE"])