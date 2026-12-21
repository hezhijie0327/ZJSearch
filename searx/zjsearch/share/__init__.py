# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The public share links for AI research threads.

A share is a row in the store's ``thread_shares`` table whose token rides
the url path (``/s/<token>``): the token IS the credential, and the content
is resolved LIVE from the thread at serve time -- the visitor replays the
thread's event log read-only through the same reducer the owner's thread
page uses, so a link always shows the thread's current state and dies with
it.  The package owns three surfaces:

- :py:mod:`searx.zjsearch.share.config` -- the availability gate (the
  store holds the rows + the ``zjsearch.feature.share`` flag);
- :py:mod:`searx.zjsearch.share.service` -- the row CRUD and the live
  payload assembly (cross-account through ``auth.service.run_as``);
- :py:mod:`searx.zjsearch.share.api` -- the HTTP edge: the HMAC-gated
  management routes (``/api/v1/shares``) and the PUBLIC ones (the
  ``/s/<token>`` page shell + the content POST that feeds the replay).
"""

import flask

from searx.zjsearch.share.api import routes


def install(app: flask.Flask) -> None:
    routes.install(app)
