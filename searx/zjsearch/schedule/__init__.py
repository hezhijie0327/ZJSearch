# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Scheduled AI research tasks: cron in, standard AI threads out.

A task is one AI research prompt + a 5-field cron expression in the
user's IANA timezone.  The ``zjsearch.schedule`` feature is available
only when the store and the AI search transport are configured; the
worker is a single in-process daemon thread (granian runs one worker --
the store and zvec already require it) and the due claim is atomic in
SQLite.
"""

import flask

from searx.zjsearch.schedule import config
from searx.zjsearch.schedule import worker
from searx.zjsearch.schedule.api import routes


def install(app: flask.Flask) -> None:
    routes.install(app)
    if config.available():
        worker.ensure_started(app)
