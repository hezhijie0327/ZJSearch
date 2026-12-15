# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""zjsearch theme: the theme's server-side Python package.

Everything the theme adds to ``searx`` core lives here instead of
top-level ``searx.zjsearch_*`` modules:

- :py:mod:`searx.zjsearch.stream` -- the streamed search pages (the boot
  shell flush + late page-data chunk).
- :py:mod:`searx.zjsearch.ai` -- the AI endpoints (AI Overview, AI
  Search) on the browser/llm/agent/runs stack.
- :py:mod:`searx.zjsearch.suggestions` -- the theme's autocomplete
  endpoint (the provider layer + the shared BM25 ranking).
- :py:mod:`searx.zjsearch.store` -- the server-side knowledge base
  (SQLite + zvec, HMAC-gated JSON endpoints).
- :py:mod:`searx.zjsearch.ranking` -- the fork's ONE BM25 ranking core
  (tokenizer, title weight, RRF fusion), shared by the classic
  bm25_reranker plugin, the AI feed's cascade and the suggestions.
- :py:mod:`searx.zjsearch.banner` -- the boot banner.

webapp.py keeps its single theme hook: it calls :py:func:`install` once at
the end of the module, which chains the feature installs; nothing here is
active until that call.
"""

import sys

import flask


def _print_banner() -> None:
    """Print the boot banner when the instance runs the ZJSearch theme.
    Mirrors ZJDNS's cmd/zjdns/banner.go: a print failure degrades to a
    stderr warning, never breaks the boot."""
    from searx import settings  # pylint: disable=import-outside-toplevel
    from searx.version import VERSION_STRING  # pylint: disable=import-outside-toplevel

    if settings['ui']['default_theme'] != 'zjsearch':
        return
    from searx.zjsearch.banner import banner  # pylint: disable=import-outside-toplevel

    try:
        sys.stdout.write(banner(VERSION_STRING))
        sys.stdout.flush()
    except UnicodeEncodeError as exc:  # pragma: no cover - glyph-poor console
        print(f"warning: writing banner: {exc}", file=sys.stderr)


def install(app: flask.Flask) -> None:
    """Chain the theme feature installs.  Called exactly once from the end
    of webapp.py; the lazy imports keep the package import itself free of
    any cycle with webapp."""
    _print_banner()
    from searx.zjsearch import stream  # pylint: disable=import-outside-toplevel,cyclic-import
    from searx.zjsearch.ai import install as ai_install  # pylint: disable=import-outside-toplevel,cyclic-import
    from searx.zjsearch.store import install as store_install  # pylint: disable=import-outside-toplevel,cyclic-import
    from searx.zjsearch.pwa import install as pwa_install  # pylint: disable=import-outside-toplevel,cyclic-import
    from searx.zjsearch.static_cache import install as static_cache_install  # pylint: disable=import-outside-toplevel,cyclic-import
    from searx.zjsearch.suggestions import install as suggestions_install  # pylint: disable=import-outside-toplevel,cyclic-import

    stream.install(app)
    ai_install(app)
    store_install(app)
    pwa_install(app)
    static_cache_install(app)
    suggestions_install(app)
