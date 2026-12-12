# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The theme's own autocomplete: ``GET /zjsearch/suggest``.

The classic ``/autocompleter`` answers ONE backend with bare strings.
This package is the theme's replacement surface:

- :py:mod:`searx.zjsearch.suggestions.providers` -- the PROVIDER layer:
  one module per provider family behind a single row contract
  (``{text, title?, subtitle?, img?}``); Google answers rich entities,
  every stock SearXNG autocomplete backend rides the classic adapter.
- :py:mod:`searx.zjsearch.suggestions.service` -- the LOGIC: the
  ``zjsearch.suggestions`` settings block, the provider fan-out, the
  merge/dedupe, the BM25 + RRF ranking (:py:mod:`searx.zjsearch.ranking`,
  the fork's one ranking core) and the image-proxy signing.
- :py:mod:`searx.zjsearch.suggestions.route` -- the thin HTTP shell.

The deployment configures the providers in its settings (the AI blocks'
shape)::

    zjsearch:
      suggestions:
        providers: [google, duckduckgo]   # any searx autocomplete backend
        max: 10                           # rows returned
"""

import flask


def install(app: flask.Flask) -> None:
    """Register the endpoint (chained from the package install; the route
    is public like /autocompleter) and expose the min-char knob to the
    boot script (a Jinja GLOBAL, so the streamed shell's raw render sees
    it too -- Flask context processors only reach render_template)."""
    from searx.zjsearch.suggestions import route, service  # pylint: disable=import-outside-toplevel

    route.install(app)
    app.jinja_env.globals["zjs_suggest_min"] = service.cfg()["min"]