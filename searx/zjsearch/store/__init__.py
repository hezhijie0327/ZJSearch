# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ZJSearch server store: SQLite for the relational data, zvec for
the BM25/vector retrieval indexes, HMAC-gated JSON endpoints.

ONE database for the whole server side -- threads, runs, events, items
(sources/documents/calls/tasks/clarify/templates), citations, memories,
attachments, resume checkpoints, usage.  The knowledge base is the first
consumer; other server-side features share the same store.

Chained from :py:func:`searx.zjsearch.install`; every route stays
unregistered unless ``zjsearch.store.enabled`` is true AND zvec is
importable, so a deployment without the optional dependency keeps the
rest of the theme intact.
"""

import flask

from searx.zjsearch.store import routes


def install(app: flask.Flask) -> None:
    routes.install(app)
