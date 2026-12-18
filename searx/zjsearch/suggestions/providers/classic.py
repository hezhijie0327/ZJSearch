# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The classic adapter: any stock ``searx.autocomplete`` backend.

The stock backends answer bare strings; the adapter lifts them into the
row contract unchanged (plain rows -- no title/subtitle/img), so a
deployment can mix them with the rich providers in one ordered list.
"""

from searx.autocomplete import backends as autocomplete_backends
from searx.zjsearch.suggestions.providers import Row


def fetch(name: str, query: str, locale: str) -> list[Row]:
    """One stock backend's rows (its own order, no metadata)."""
    backend = autocomplete_backends.get(name)
    if backend is None:
        return []
    return [{"text": text} for text in backend(query, locale) if isinstance(text, str) and text.strip()]