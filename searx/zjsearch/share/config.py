# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The share feature's availability gate.

The store holds the rows, so no store means no sharing; the
``zjsearch.feature.share.enabled`` flag (default TRUE, the standard
``llm.feature_enabled`` contract) is the kill switch -- the page-data
capability answers ``None`` and the client hides the share entry point.
"""

from __future__ import annotations

from searx.zjsearch.ai.llm.config import feature_enabled


def available() -> bool:
    from searx.zjsearch.store import config  # pylint: disable=import-outside-toplevel,cyclic-import

    return config.configured() and feature_enabled("share")
