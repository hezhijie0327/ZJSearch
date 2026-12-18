# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ZJSearch server store's settings block (``zjsearch.store``).

The store is opt-in and lives entirely on the server: SQLite owns the
relational data (threads / runs / events / items / memories / attachments)
and zvec owns the retrieval indexes (BM25 + vectors).  When the block is
missing, disabled, or zvec is not importable, the routes stay unregistered
and the client hides the library entry point -- the rest of the search
stack is unaffected.
"""

from __future__ import annotations

import os
import typing as t

from searx.zjsearch.ai.core import config as core_config

DEFAULT_MAX_BODY_CHARS = 60_000


def cfg() -> dict[str, t.Any]:
    return core_config.zj_block("store")


def enabled() -> bool:
    return bool(cfg().get("enabled", False))


def zvec_available() -> bool:
    try:
        import zvec  # noqa: F401  pylint: disable=import-outside-toplevel,unused-import
    except Exception:  # pylint: disable=broad-exception-caught
        return False
    return True


def configured() -> bool:
    return enabled() and zvec_available()


def data_path() -> str:
    """The durable store directory -- ONE folder per library:
    ``store.db`` (SQLite metadata/events) + ``vectors/`` (the zvec
    indexes) + ``attachments/``.  Back up, migrate or wipe the folder as
    a unit.  The configured ``path`` wins; the container should point it
    at a mounted volume, else a platform cache directory is used."""
    raw = str(cfg().get("path") or "").strip()
    if raw:
        return os.path.abspath(os.path.expanduser(raw))
    base = os.environ.get("SEARXNG_CACHE_DIR") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "searxng", "zjsearch-store")


def max_body_chars() -> int:
    try:
        value = int(cfg().get("max_body_chars") or DEFAULT_MAX_BODY_CHARS)
    except (TypeError, ValueError):
        value = DEFAULT_MAX_BODY_CHARS
    return max(1_000, value)