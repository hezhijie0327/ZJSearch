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
anonymous SearXNG API surface (the ``/autocompleter``, ``/config``,
``/metrics``, ``/stats/errors``, ``/logo/*``, ``/healthz``,
``/client<token>.css``, ``/info/<locale>/…``, ``/rss.xsl``,
``/clear_cookies`` routes) simply does not exist in this application --
and the ZJSearch route surface is declared IN FULL.  Everything this
deployment actually serves is a ZJSearch route; nothing else is exposed.

THE SURFACE (paths are NOUNS, the method is the verb):

- pages (server shells, one per reachable UI surface):
  ``/`` · ``/preferences`` · ``/stats`` · ``/knowledge`` ·
  ``/thread/<id>`` · ``/debug/{thread,overview,spend}`` ·
  ``/login`` · ``/login/start`` · ``/login/callback`` · ``/logout``
- documents no browser UI needs but crawlers/search boxes do:
  ``/robots.txt`` · ``/manifest.json`` · ``/opensearch.xml`` ·
  ``/favicon.ico`` · ``/sw.js``
- the UI's search address: ``/search`` (the streamed page)
- the API, all under ``/api/v1``:
  ``search`` (json|csv|rss), ``suggest``, ``config``,
  ``me``, ``preferences``, ``keys``, ``accounts``, ``stats``,
  ``favicon``, ``image``, ``files/upload``, ``runs`` (+ ``<key>/…``),
  ``decision``, ``embeddings``, ``rerank``, ``browser``, ``kb/*``.

Running the upstream entrypoint instead (``searx.webapp:app``) yields
the pristine upstream application: ``searx/webapp.py`` carries NO fork
changes and its one-time install hook is gone.
"""

import typing as t

import flask
import searx.webapp as upstream  # isort:skip -- the bootstrap must run first
from searx.zjsearch import apikit
from searx.zjsearch import search_page as zjs_stream
from searx.zjsearch.auth import route as auth_route

app = upstream.app

# -- THE TAKEOVER ---------------------------------------------------------
# the upstream rules and their view mapping go; the upstream
# before_request hooks (preference cookies, limiter) stay -- they are the
# machinery every request still needs.
from werkzeug.exceptions import HTTPException  # pylint: disable=wrong-import-position,import-outside-toplevel
from werkzeug.routing import Map  # pylint: disable=wrong-import-position,import-outside-toplevel

app.url_map = Map()
app.view_functions.clear()

# THE BODY ENVELOPE: every /api/v1 JSON route parses the full body before
# any field validation, and the multipart upload spools it to disk -- an
# unbounded request body is a memory/DoS lever on a public surface.  128 MB
# covers the honest maximum (the upload route's 4 x 20 MB documents plus
# multipart overhead, the run POST's capped inline attachments) and nothing
# else gets in; werkzeug answers 413.
app.config["MAX_CONTENT_LENGTH"] = 128 * 1024 * 1024


def _ui(rule: str, endpoint: str, view: t.Callable, methods: tuple[str, ...] = ("GET",)) -> None:
    """One borrowed upstream view under its ORIGINAL endpoint name (the
    templates' ``url_for`` calls keep resolving)."""
    app.add_url_rule(rule, endpoint=endpoint, view_func=view, methods=list(methods))


def _robots() -> flask.Response:
    """The closed surface's crawler contract (the upstream view hard-codes
    the retired ``/info`` / ``/image`` addresses).  The API, the per-account
    pages and the QA stages are not crawlable; a search page's ``?q=`` URL
    is excluded wholesale."""
    body = """User-agent: *
Allow: /
Disallow: /api/
Disallow: /thread/
Disallow: /s/
Disallow: /debug/
Disallow: /knowledge
Disallow: /preferences
Disallow: /stats
Disallow: /login
Disallow: /*?*q=*
"""
    return flask.Response(body, mimetype="text/plain")


# the pages
_ui("/", "index", upstream.index, ("GET", "POST"))
# /preferences and /stats are CLIENT routes with no server surface at all:
# their payload is the /api/v1 twin and the client opens the drawer from
# the pathname.  A direct visit still boots the app -- see CLIENT_ROUTES
# below, where the 404 handler hands those two addresses the shell instead
# of a 404 document.

# documents (crawlers, browsers, feed readers)
_ui("/robots.txt", "robots", _robots)
_ui("/manifest.json", "manifest", upstream.manifest)
_ui("/opensearch.xml", "opensearch", upstream.opensearch)
_ui("/favicon.ico", "favicon", upstream.favicon)

# THE SEARCH SPLIT: `/search` is the UI's address (the page), the API
# lives at `/api/v1/search` (json|csv|rss) -- each route answers only its
# own shape and points at the other for anything else
_ui("/search", "search", zjs_stream.search_view, ("GET", "POST"))
_ui(
    apikit.rule("/search"),
    "zjs_api_search",
    zjs_stream.api_search_view,
    ("GET", "POST"),
)


def _api_no_cache(view: t.Callable) -> t.Callable:
    """An upstream JSON GET under the /api/v1 prefix: the upstream views
    answer a bare jsonify with no cache header -- wrap them so the API
    prefix carries ONE explicit policy (the limiter config / plugin list
    must not be shared-cached)."""

    def wrapped(*args, **kwargs):
        response = flask.make_response(view(*args, **kwargs))
        response.headers.setdefault("Cache-Control", "no-cache")
        return response

    wrapped.__name__ = getattr(view, "__name__", "wrapped")
    return wrapped


_ui(apikit.rule("/config"), "zjs_api_config", _api_no_cache(upstream.config))
_ui(
    apikit.rule("/engines"),
    "engine_descriptions",
    _api_no_cache(upstream.engine_descriptions),
)
# the signed asset proxies keep their endpoint names (the signers inside
# the upstream helpers build the URLs through url_for)
_ui(apikit.rule("/image"), "image_proxy", upstream.image_proxy)

# the zjsearch packages
from searx.zjsearch import admin as admin_routes  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch import engine_stats  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch import favicon as favicon_routes  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch import prefs as prefs_routes  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.ai import install as ai_install  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.ai.runtime.auto_resume import (
    install as auto_resume_install,
)  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.store import (
    install as store_install,
)  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.pwa import install as pwa_install  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.static_cache import (
    install as static_cache_install,
)  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch.suggestions import (
    install as suggestions_install,
)  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch import schedule as schedule_routes  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch import share as share_routes  # pylint: disable=wrong-import-position,import-outside-toplevel

from searx.zjsearch import print_banner as zjs_banner  # pylint: disable=wrong-import-position,import-outside-toplevel

zjs_banner()
# the engine metrics ride the server store's SQLite database (all workers /
# all users' requests aggregate, numbers survive a restart; admin reset is
# the only wipe) -- swap the upstream in-memory storages right after the
# upstream bootstrap ran its own initialize
engine_stats.install()
ai_install(app)
store_install(app)
auto_resume_install(app)
pwa_install(app)
static_cache_install(app)
suggestions_install(app)
# the identity bind point comes FIRST (prefs reads the bound account)
auth_route.install(app)
prefs_routes.install(app)
admin_routes.install(app)
favicon_routes.install(app)
schedule_routes.install(app)
share_routes.install(app)


CLIENT_ROUTES = {"/preferences", "/stats"}


@app.errorhandler(404)
def _client_route_shell(err):
    """The SPA's seam: an address the CLIENT owns (the drawer pages, whose
    data comes from /api/v1) boots the app shell; anything else keeps the
    borrowed upstream 404 document."""
    from searx.extended_types import sxng_request  # pylint: disable=import-outside-toplevel

    path = sxng_request.path.rstrip("/") or "/"
    if path.startswith("/api/"):
        # the API never answers an HTML document: one JSON error shape;
        # an explicit abort description still rides the message field
        payload = {"error": "not_found"}
        if err.description:
            payload["message"] = err.description
        return flask.jsonify(payload), 404
    if sxng_request.method == "GET" and path in CLIENT_ROUTES:
        return upstream.index()
    return upstream.page_not_found(err)


@app.errorhandler(HTTPException)
def _api_http_error(err):
    """Every HTTPException raised under ``/api/`` answers the ONE JSON
    error shape (the route code's ``flask.abort(403)`` used to fall
    through to Flask's HTML error page).  Non-API requests keep their
    document faces."""
    from searx.extended_types import sxng_request  # pylint: disable=import-outside-toplevel

    if not sxng_request.path.startswith("/api/"):
        return err.get_response()
    payload = {"error": str(err.name or "error").lower().replace(" ", "_")}
    if err.description:
        payload["message"] = err.description
    return flask.jsonify(payload), err.code


application = app

# granian's runtime knobs (the interface and the address are CLI arguments
# below, because they come from the deployment's settings).  BLOCKING
# THREADS is the concurrency cap in WSGI mode -- one thread per in-flight
# request for its WHOLE duration, and this app's lanes are long-lived
# (the streamed search holds one for the engine round, an AI run's
# NDJSON stream holds one for minutes), so headroom is the point; the
# pool spawns on demand and idles back out.  WORKERS stays 1: the run
# host, the browser session and the executors are in-process state.
_GRANIAN_ENV = {
    "GRANIAN_PROCESS_NAME": "zjsearch",
    "GRANIAN_WEBSOCKETS": "false",
    "GRANIAN_WORKERS_KILL_TIMEOUT": "30s",
    "GRANIAN_BLOCKING_THREADS_IDLE_TIMEOUT": "5m",
}

# the blocking-thread cap: every attached AI stream holds one thread for
# minutes, so the old cores-derived ceiling (16 at most) let a dozen
# concurrent viewers starve EVERY request, the classic search included.
# A thread parked on its subscription queue does not hold the GIL, so the
# headroom is nearly free; granian's "more threads than cores" warning is
# expected and harmless here.  Operators override it with
# GRANIAN_BLOCKING_THREADS.
_GRANIAN_BLOCKING_THREADS = 128


def _serve() -> None:
    """Serve the hijacked app with GRANIAN on the settings' address.

    ``server.bind_address`` / ``server.port`` in the DEPLOYMENT's settings
    file are the source of truth (the container image must not pin a port:
    a deployment that moves its instance only edits its own config).  The
    CLI arguments win over granian's own ``GRANIAN_*`` env, so the image
    keeps those for tuning (threads, timeouts) and never for the address.
    Without granian installed (a bare dev venv) the upstream dev runner
    takes over.
    """
    import os  # pylint: disable=import-outside-toplevel
    import sys  # pylint: disable=import-outside-toplevel

    from searx import get_setting  # pylint: disable=import-outside-toplevel

    try:
        from granian.cli import cli  # pylint: disable=import-outside-toplevel
    except ImportError:
        upstream.run()
        return
    # the server's tuning is the ENTRYPOINT's knowledge, not the image's:
    # `setdefault` keeps every value an operator sets in the real
    # environment, and granian reads them through its own envvar prefix
    env = {"GRANIAN_BLOCKING_THREADS": str(_GRANIAN_BLOCKING_THREADS), **_GRANIAN_ENV}
    for key, value in env.items():
        os.environ.setdefault(key, value)
    sys.argv = [
        "granian",
        "--interface",
        "wsgi",
        "--host",
        str(get_setting("server.bind_address") or "0.0.0.0"),
        "--port",
        str(get_setting("server.port") or 8888),
        "searx.zjsearch.webapp:app",
    ]
    cli(auto_envvar_prefix="GRANIAN")


# ``python -m searx.zjsearch.webapp`` (the container's CMD) must actually
# SERVE: without this the module imports everything -- banner included --
# and exits, and the container restarts in a loop.
if __name__ == "__main__":
    _serve()
