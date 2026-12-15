# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ZJSearch entrypoint: the HIJACKED upstream application.

``import searx.webapp`` runs the ENTIRE upstream bootstrap (settings,
engines, plugins, answerers, favicon resolver, limiter, valkey/cache,
jinja environment) -- nothing of the infrastructure is re-implemented
here, and future upstream bootstrap work lands automatically.  The
module-level import is deliberately the first statement: everything the
upstream does at import time has already happened by the time this file
continues.

What follows is the TAKEOVER: the upstream url_map is cleared -- the
anonymous SearXNG API surface (the ``format=csv|rss`` outputs, the
``/autocompleter``, ``/config``, ``/metrics``, ``/stats/errors``,
``/logo/*`` routes) simply does not exist in this application -- and
the ZJSearch route surface is declared IN FULL:

- the borrowed upstream views for the UI contract the theme relies on
  (endpoint names match the templates' ``url_for`` calls exactly);
- the ``/api/v1/*`` programmatic surface (this file hosts the classic
  search JSON -- the upstream ``search.formats`` setting stays untouched);
- the zjsearch packages' installs (stream-as-view, ai, store, auth,
  suggestions, pwa, static cache).

Running the upstream entrypoint instead (``searx.webapp:app``) yields
the pristine upstream application: ``searx/webapp.py`` carries NO fork
changes and its one-time install hook is gone.
"""

import typing as t
from io import StringIO

import flask

import searx.webapp as upstream  # isort:skip -- the bootstrap must run first
from searx import webutils
from searx.extended_types import sxng_request
from searx.search import SearchWithPlugins
from searx.webadapter import get_search_query_from_webapp
from searx.zjsearch import search_page as zjs_stream
from searx.zjsearch.auth import route as auth_route

app = upstream.app

# -- THE TAKEOVER ---------------------------------------------------------
# the upstream rules and their view mapping go; the upstream
# before_request hooks (preference cookies, limiter) stay -- they are the
# machinery every request still needs.
from werkzeug.routing import Map  # pylint: disable=wrong-import-position,import-outside-toplevel

app.url_map = Map()
app.view_functions.clear()


def _ui(rule: str, endpoint: str, view: t.Callable, methods: tuple[str, ...] = ("GET",)) -> None:
    """One borrowed upstream view under its ORIGINAL endpoint name (the
    templates' ``url_for`` calls keep resolving)."""
    app.add_url_rule(rule, endpoint=endpoint, view_func=view, methods=list(methods))


# the UI contract (borrowed upstream views)
_ui("/", "index", upstream.index, ("GET", "POST"))
_ui("/search", "search", zjs_stream.search_view, ("GET", "POST"))
_ui("/healthz", "health", upstream.health)
_ui("/client<token>.css", "client_token", upstream.client_token, ("GET", "POST"))
_ui("/info/<locale>/<pagename>", "info", upstream.info)
_ui("/preferences", "preferences", upstream.preferences, ("GET", "POST"))
_ui("/favicon_proxy", "favicon_proxy", upstream.favicons.favicon_proxy)
_ui("/image", "image_proxy", upstream.image_proxy)
_ui("/engine_descriptions.json", "engine_descriptions", upstream.engine_descriptions)
_ui("/stats", "stats", upstream.stats)
_ui("/rss.xsl", "rss_xsl", upstream.rss_xsl, ("GET", "POST"))
_ui("/robots.txt", "robots", upstream.robots)
_ui("/opensearch.xml", "opensearch", upstream.opensearch)
_ui("/manifest.json", "manifest", upstream.manifest)
_ui("/favicon.ico", "favicon", upstream.favicon)
_ui("/clear_cookies", "clear_cookies", upstream.clear_cookies)


def _api_search() -> flask.Response:
    """``GET|POST /api/v1/search?format=json|csv|rss`` -- the classic
    meta-search as a programmatic API.  Our OWN handler over the shared
    search infrastructure (the query adapter, the ``SearchWithPlugins``
    processor, the upstream serializers); the upstream ``search.formats``
    setting is not consulted -- this endpoint is ZJSearch's, its auth
    rides the app's identity bind (oidc mode answers 401 without a
    credential).  json is the default; csv and rss keep upstream parity
    (the CSV attachment and the opensearch RSS document)."""
    output_format = str(sxng_request.form.get("format") or "json").lower()
    if output_format not in ("json", "csv", "rss"):
        return flask.jsonify({"error": "format must be json|csv|rss"}), 422
    if not sxng_request.form.get("q"):
        return flask.jsonify({"error": "q required"}), 400
    try:
        search_query, _raw_text_query, _suggestions, _answers, _selected_locale = get_search_query_from_webapp(
            sxng_request.preferences, sxng_request.form
        )
        search_obj = SearchWithPlugins(search_query, sxng_request, sxng_request.user_plugins)
        result_container = search_obj.search()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        app.logger.exception("api search error: %r", exc)
        return flask.jsonify({"error": "search error"}), 500
    if result_container.redirect_url:
        return flask.redirect(result_container.redirect_url)
    if output_format == "json":
        return flask.Response(webutils.get_json_response(search_query, result_container), mimetype="application/json")
    if output_format == "csv":
        csv_stream = webutils.CSVWriter(StringIO())
        webutils.write_csv_response(csv_stream, result_container)
        csv_stream.stream.seek(0)
        response = flask.Response(csv_stream.stream.read(), mimetype="application/csv")
        response.headers.add("Content-Disposition", f"attachment;Filename=zjsearch_-_{search_query.query}.csv")
        return response
    return flask.Response(
        upstream.render("opensearch_response_rss.xml", results=result_container.get_ordered_results(), q=sxng_request.form["q"]),
        mimetype="text/xml",
    )


_ui("/api/v1/search", "zjs_api_search", _api_search, ("GET", "POST"))
_ui("/api/v1/config", "zjs_api_config", upstream.config)

# the zjsearch packages: the route surface migrates here (the upstream
# hook is gone -- this entrypoint is the only installer)
from searx.zjsearch.ai import install as ai_install  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.store import install as store_install  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.pwa import install as pwa_install  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.static_cache import install as static_cache_install  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.suggestions import install as suggestions_install  # pylint: disable=wrong-import-position,import-outside-toplevel

from searx.zjsearch import print_banner as zjs_banner  # pylint: disable=wrong-import-position,import-outside-toplevel

zjs_banner()
ai_install(app)
store_install(app)
pwa_install(app)
static_cache_install(app)
suggestions_install(app)
auth_route.install(app)


application = app
