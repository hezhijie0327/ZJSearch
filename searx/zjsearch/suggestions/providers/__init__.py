# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The suggestions provider layer: ONE row contract, one module per
provider family.

A provider answers a query with rows shaped ``{text, title?, subtitle?,
img?}``:

- ``text`` (required) -- what the client inserts on pick, the provider's
  own query suggestion;
- ``title`` / ``subtitle`` (rich) -- the entity's display name and kind
  (Google's ``zh`` / ``zi``): the row renders two lines instead of one;
- ``img`` (rich) -- the raw thumbnail URL (Google's ``zs``); the SERVICE
  signs it through /image_proxy, a provider never proxies by itself.

Rich providers register in :data:`PROVIDERS` (one line per module,
mirroring the llm SDK registry); every other configured name is looked up
in the stock ``searx.autocomplete`` backends through the classic adapter.
Adding a provider = one module + one :data:`PROVIDERS` entry.
"""

import typing as t

Row = dict[str, t.Any]
"""One suggestion row: ``{text, title?, subtitle?, img?}``."""

Provider = t.Callable[[str, str], list[Row]]
"""One provider: ``(query, sxng locale) -> rows``."""

# the provider modules import `Row` from this package -- they must load
# AFTER the contract above is defined (a partial module would lack it)
from searx.autocomplete import backends as autocomplete_backends  # noqa: E402  pylint: disable=wrong-import-position
from searx.zjsearch.suggestions.providers import (  # noqa: E402  pylint: disable=wrong-import-position
    bilibili,
    bing,
    brave,
    classic,
    google,
    sina,
    toutiao,
    wikipedia,
)

PROVIDERS: dict[str, Provider] = {
    "google": google.fetch,
    "brave": brave.fetch,
    "bing": bing.fetch,
    "wikipedia": wikipedia.fetch,
    "toutiao": toutiao.fetch,
    "sina": sina.fetch,
    "bilibili": bilibili.fetch,
}
"""The theme's own providers (they answer title/subtitle/img where the
source has them).  A name here SHADOWS the stock backend of the same
name (wikipedia: our REST-search rows beat the opensearch titles)."""


def fetch(name: str, query: str, locale: str) -> list[Row]:
    """One configured provider's rows: a rich provider when the name is
    registered, the stock autocomplete backend otherwise (unknown names
    answer nothing -- the service logs them)."""
    provider = PROVIDERS.get(name)
    if provider is not None:
        return provider(query, locale)
    if name in autocomplete_backends:
        return classic.fetch(name, query, locale)
    return []