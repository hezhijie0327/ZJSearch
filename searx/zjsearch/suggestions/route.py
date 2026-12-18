# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""``GET /api/v1/suggest?q=…``: the thin HTTP shell.

The query parse and the JSON envelope only -- config, fan-out, merge,
ranking and the image-proxy signing live in
:py:mod:`searx.zjsearch.suggestions.service`.
"""

import json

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
        # the response MIME must match the declared type (Safari/browser
        # parsers expect application/x-suggestions+json), the first element
        # must echo the RAW typed query (Firefox and Chromium drop the list
        # when it differs), and the request must stay inside the browser's
        # suggestion deadline (Firefox aborts after 500 ms by default).
        rows = (
            service.suggest(
                query,
                budget=service.ADDRESS_BAR_BUDGET,
                grace=service.ADDRESS_BAR_GRACE,
            ).get("items")
            or []
        )
        texts = [str(row.get("text") or "") for row in rows if row.get("text")]
        relevances = {"google:suggestrelevance": [600 - i for i in range(len(texts))]}
        resp = flask.Response(
            json.dumps([query, texts, [], [], relevances], ensure_ascii=False),
            mimetype="application/x-suggestions+json",
        )
    else:
        resp = apikit.json(service.suggest(query))
    # both lanes: suggestions are per-query, never cached
    resp.headers["Cache-Control"] = "no-cache"
    return resp


def install(app: flask.Flask) -> None:
    app.add_url_rule(apikit.rule("/suggest"), "zjsearch_suggest", _view, methods=["GET"])
