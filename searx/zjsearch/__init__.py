# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""zjsearch theme: the theme's server-side Python package.

Everything the theme adds to ``searx`` core lives here instead of
top-level ``searx.zjsearch_*`` modules:

- :py:mod:`searx.zjsearch.webapp` -- the HIJACKED entrypoint: boots the
  upstream infrastructure, clears its route table and declares the
  ZJSearch surface (``/api/v1/*`` + prefix-free pages).
- :py:mod:`searx.zjsearch.search_page` -- the streamed ``/search`` view
  (the boot shell flush + late page-data chunk).
- :py:mod:`searx.zjsearch.auth` -- the identity layer (modes, session,
  API keys, the OIDC provider).
- :py:mod:`searx.zjsearch.ai` -- the AI stack (nine packages) and its
  endpoints.
- :py:mod:`searx.zjsearch.store` -- the server-side knowledge base
  (SQLite + zvec, account-scoped).
- :py:mod:`searx.zjsearch.suggestions` -- the theme's autocomplete
  (provider layer + the shared BM25 ranking).
- :py:mod:`searx.zjsearch.ranking` -- the fork's ONE BM25 ranking core
  (tokenizer, title weight, RRF fusion).
- :py:mod:`searx.zjsearch.banner` -- the boot banner.

Upstream ``searx/webapp.py`` carries NO fork changes: this package is
installed by its own entrypoint only.
"""

import os
import sys

_BANNER_ENV = "ZJSEARCH_BANNER_PRINTED"
"""The cross-process marker.  ``print_banner`` runs at module import, and
``searx.zjsearch.webapp`` is imported once by the boot process and again
by every granian worker -- so a plain import hook printed the banner
three times per boot.  The first printer exports this variable; the
forked/spawned workers inherit it and stay quiet."""


def print_banner() -> None:
    """Print the boot banner when the instance runs the ZJSearch theme.
    Mirrors ZJDNS's cmd/zjdns/banner.go: a print failure degrades to a
    stderr warning, never breaks the boot.  Printed at most ONCE per boot
    -- see :data:`_BANNER_ENV`."""
    from searx import settings  # pylint: disable=import-outside-toplevel
    from searx.version import VERSION_STRING  # pylint: disable=import-outside-toplevel

    if settings["ui"]["default_theme"] != "zjsearch":
        return
    if os.environ.get(_BANNER_ENV):
        return
    os.environ[_BANNER_ENV] = "1"
    from searx.zjsearch.banner import banner  # pylint: disable=import-outside-toplevel

    try:
        sys.stdout.write(banner(VERSION_STRING))
        sys.stdout.flush()
    except UnicodeEncodeError as exc:  # pragma: no cover - glyph-poor console
        print(f"warning: writing banner: {exc}", file=sys.stderr)
