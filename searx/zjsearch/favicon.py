# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""``/api/v1/favicon`` -- THE favicon channel, one route for both halves.

- ``GET  /api/v1/favicon?authority=…&h=…`` -- the signed BYTES proxy
  (the classic results' path: the resolver preference, the server cache,
  the data-URL fast path).  The view is the upstream one and the endpoint
  name stays ``favicon_proxy`` (the signers inside
  ``searx.favicons.proxy.favicon_url`` build the URL through
  ``url_for``).
- ``POST /api/v1/favicon {host}`` -- mint a host's favicon url for the
  surfaces that never pass the template serialization (knowledge rows,
  the run's page-read / browser sources, the recalled pages behind a
  citation).

The old split (``/favicon_proxy`` for bytes, a knowledge-namespaced route
for the minting) is retired: one path, two methods.
"""

import flask

from searx.zjsearch import apikit
from searx.extended_types import sxng_request
from searx.zjsearch.ai.api import http


def favicon_bytes():
    """The signed bytes proxy (the upstream view, reached through
    ``url_for('favicon_proxy')``)."""
    from searx import webapp as upstream  # pylint: disable=import-outside-toplevel

    return upstream.favicons.favicon_proxy()


def favicon_mint() -> flask.Response:
    """Mint a host's favicon url (the theme's programmatic half).  Gated
    like the surfaces that consume it (the knowledge rows / AI sources):
    a deployment without the AI stack has no page-data token to spend."""
    from searx.zjsearch.ai.runtime.profile import enabled  # pylint: disable=import-outside-toplevel

    payload = http.token_payload(gate=enabled())
    host = str(payload.get("host") or "").strip()
    if not host:
        flask.abort(422)
    from searx.favicons.proxy import favicon_url  # pylint: disable=import-outside-toplevel

    return apikit.json({"favicon": favicon_url(host) or ""})


def install(app: flask.Flask) -> None:
    app.add_url_rule(apikit.rule("/favicon"), "favicon_proxy", favicon_bytes, methods=["GET"])
    app.add_url_rule(apikit.rule("/favicon"), "zjs_favicon", favicon_mint, methods=["POST"])
