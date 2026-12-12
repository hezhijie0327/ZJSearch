# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""``GET /zjsearch/suggest?q=…``: the thin HTTP shell.

The query parse and the JSON envelope only -- config, fan-out, merge,
ranking and the image-proxy signing live in
:py:mod:`searx.zjsearch.suggestions.service`.
"""

import flask

from searx.extended_types import sxng_request
from searx.zjsearch.suggestions import service


def _view() -> flask.Response:
    resp = flask.jsonify(service.suggest(str(sxng_request.args.get("q") or "")))
    resp.headers["Cache-Control"] = "no-cache"
    return resp


def install(app: flask.Flask) -> None:
    app.add_url_rule("/zjsearch/suggest", "zjsearch_suggest", _view, methods=["GET"])