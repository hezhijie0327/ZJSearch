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
- the API, all under ``/api/v1``:
  ``search`` (html stream AND json|csv|rss), ``suggest``, ``config``,
  ``me``, ``preferences``, ``keys``, ``accounts``, ``stats``,
  ``favicon``, ``image``, ``files/upload``, ``runs`` (+ ``<key>/…``),
  ``decision``, ``embeddings``, ``rerank``, ``browser``, ``kb/*``.

Running the upstream entrypoint instead (``searx.webapp:app``) yields
the pristine upstream application: ``searx/webapp.py`` carries NO fork
changes and its one-time install hook is gone.
"""

import typing as t

import searx.webapp as upstream  # isort:skip -- the bootstrap must run first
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


# the pages
_ui("/", "index", upstream.index, ("GET", "POST"))
# the two drawer addresses serve the APP SHELL: their payload is the
# /api/v1 twin (the client opens the drawer from the pathname), so no HTML
# surface is rendered for them any more
_ui("/preferences", "preferences", upstream.index)
_ui("/stats", "stats", upstream.index)

# documents (crawlers, browsers, feed readers)
_ui("/robots.txt", "robots", upstream.robots)
_ui("/manifest.json", "manifest", upstream.manifest)
_ui("/opensearch.xml", "opensearch", upstream.opensearch)
_ui("/favicon.ico", "favicon", upstream.favicon)

# THE ONE SEARCH ENDPOINT: the page (streamed HTML) and the programmatic
# API (format=json|csv|rss) live together -- one route, the format picks
_ui("/api/v1/search", "search", zjs_stream.search_view, ("GET", "POST"))
_ui("/api/v1/config", "zjs_api_config", upstream.config)
_ui("/api/v1/engines", "engine_descriptions", upstream.engine_descriptions)
# the signed asset proxies keep their endpoint names (the signers inside
# the upstream helpers build the URLs through url_for)
_ui("/api/v1/image", "image_proxy", upstream.image_proxy)

# the zjsearch packages
from searx.zjsearch import admin as admin_routes  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch import favicon as favicon_routes  # pylint: disable=wrong-import-position,import-outside-toplevel
from searx.zjsearch import prefs as prefs_routes  # pylint: disable=wrong-import-position,import-outside-toplevel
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
# the identity bind point comes FIRST (prefs reads the bound account)
auth_route.install(app)
prefs_routes.install(app)
admin_routes.install(app)
favicon_routes.install(app)


application = app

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
    import sys  # pylint: disable=import-outside-toplevel

    from searx import get_setting  # pylint: disable=import-outside-toplevel

    try:
        from granian.cli import cli  # pylint: disable=import-outside-toplevel
    except ImportError:
        upstream.run()
        return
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