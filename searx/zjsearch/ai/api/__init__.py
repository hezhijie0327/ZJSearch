# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The AI stack's HTTP surface: the route package and the page shells.

``routes/`` holds one module per endpoint family (the search stream, the
run host's attach/control/journal lane, the model proxies, the browser
input channel); ``pages/`` holds the HTML shells that carry the
page-data tokens.  Both are thin: parsing + the shared prologue live in
:py:mod:`http`, the work lives in ``tasks``/``runtime``.
"""

import flask


def install(app: flask.Flask) -> None:
    """Register every AI endpoint; chained from the package install
    (``searx.zjsearch.ai``).  Each route module stays silent unless its
    feature is enabled and fully configured."""
    from searx.zjsearch.ai.api.pages import debug, knowledge, thread  # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.api.routes import (  # pylint: disable=import-outside-toplevel
        browser_input,
        decision,
        embed,
        kb_favicon,
        rerank,
        run_host,
        search,
    )

    thread.install(app)
    debug.install(app)
    knowledge.install(app)
    search.install(app)
    decision.install(app)
    run_host.install(app)
    # the KB pair (embed / rerank) and the browser session's input
    # channel: their domains live outside /ai, their implementation home
    # is this package.  The store's own writes (settle / archives / memory
    # / tags) are server-side now -- no client-facing ingest routes.
    embed.install(app)
    rerank.install(app)
    kb_favicon.install(app)
    browser_input.install(app)