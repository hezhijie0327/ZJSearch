# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

"""AI Search: the LEDGER's near-duplicate gate.

:py:func:`near_duplicate` -- a new ledger fact vs the established ones:
an embedding nearest-neighbour above the duplicate floor.  The
consistency scan that once lived here (a decision noul judging whether a
new fact contradicted an established one) was removed in 2026-12 with the
other framework-side decision calls: the researcher judges conflicts
itself through the ``evaluate`` tool.  The PROVIDER call rides
:py:mod:`llm.embed` directly (no tools, no model turns).
"""

import logging
import typing as t

from searx.zjsearch.ai.llm import embed as embed_service

logger = logging.getLogger(__name__)

DEDUP_SIMILARITY = 0.92
"""The near-duplicate floor (the memory-dedup threshold): two ledger
facts this alike read as one fact rephrased -- the second is dropped and
its refs merge into the survivor."""


def near_duplicate(text: str, established: list[str], account: t.Any = None) -> int | None:
    """The established fact ``text`` duplicates (its 0-based index), or
    ``None``: embedding nearest-neighbour above :py:data:`DEDUP_SIMILARITY`
    -- the small-model pathology where one fact is rephrased three ways
    ends here instead of tripling the ledger.  Embedding-only (no
    decision call), fail-open."""
    if not (text and established and embed_service.enabled() and embed_service.configured()):
        return None
    try:
        batch = embed_service.run_batch([text] + list(established), timeout=8.0, account=account)
    except Exception as exc:  # pylint: disable=broad-except
        logger.debug("zjsearch_audit: ledger dedup embed failed: %s", exc)
        return None
    if not batch or len(batch[0]) != len(established) + 1:
        return None
    vectors = batch[0]
    probe = vectors[0]
    best = max(range(len(established)), key=lambda i: embed_service.cosine(probe, vectors[i + 1]))
    if embed_service.cosine(probe, vectors[best + 1]) < DEDUP_SIMILARITY:
        return None
    return best
