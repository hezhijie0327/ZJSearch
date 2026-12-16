# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""``GET /api/v1/suggest?q=…``: the thin HTTP shell.

The query parse and the JSON envelope only -- config, fan-out, merge,
ranking and the image-proxy signing live in
:py:mod:`searx.zjsearch.suggestions.service`.
"""

import flask

from searx.zjsearch import apikit
from searx.extended_types import sxng_request
from searx.zjsearch.suggestions import service


def _view() -> flask.Response:
    query = str(sxng_request.args.get("q") or "")
    if sxng_request.args.get("stream") == "1":
        # the progressive lane: one NDJSON line per arriving provider batch
        # (stream_with_context keeps the request alive for the lazy
        # generator's preferences/proxy signing)
        resp = flask.Response(
            flask.stream_with_context((line.encode("utf-8", "replace") for line in service.suggest_stream(query))),
            mimetype="application/x-ndjson",
        )
        resp.headers["X-Accel-Buffering"] = "no"
    elif sxng_request.args.get("format") == "opensearch":
        # the OpenSearch suggestions contract (what /opensearch.xml's
        # suggestions Url promises and a browser address bar parses):
        # [query, [suggestions...], [descriptions], [urls], {metadata}]
        rows = service.suggest(query).get("items") or []
        texts = [str(row.get("text") or "") for row in rows if row.get("text")]
        resp = apikit.json([query, texts, [], [], {}])
    else:
        resp = apikit.json(service.suggest(query))
    # both lanes: suggestions are per-query, never cached
    resp.headers["Cache-Control"] = "no-cache"
    return resp


def install(app: flask.Flask) -> None:
    app.add_url_rule(apikit.rule("/suggest"), "zjsearch_suggest", _view, methods=["GET"])
