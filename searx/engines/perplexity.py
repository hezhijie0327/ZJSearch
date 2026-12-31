# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Perplexity Search API -- ranked web rows from Perplexity's own index
(`API docs`_): title, URL, query-relevant page text and dates per result.
The endpoint carries no generated answer (that is the Agent API's job) --
never point this engine at ``/chat/completions``.

.. _API docs: https://docs.perplexity.ai/api-reference/search-post

The engine REQUIRES a paid API key (create one in the `API console`_);
every successful request is billed (failures and rate-limited calls are
not).

.. _API console: https://console.perplexity.ai/project/keys

.. code:: yaml

  - name: perplexity
    engine: perplexity
    shortcut: pplx
    api_key: "pplx-..."
    disabled: false

The API has no pagination -- one call answers up to :py:obj:`results_per_page`
rows (the web/fast lanes cap at 20).  ``time_range`` rides
``search_recency_filter`` (the API's relative publication filter); the
search ``language`` rides ``search_language_filter`` (ISO 639-1 primary
subtag).
"""

import typing as t

from dateutil import parser
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

PplxSearchType = t.Literal["web", "fast"]

about = {
    "website": "https://www.perplexity.ai",
    "wikidata_id": None,
    "official_api_documentation": "https://docs.perplexity.ai/api-reference/search-post",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general"]
# the API has no pagination -- one call, up to `results_per_page` rows (cap 20)
paging = False

base_url = "https://api.perplexity.ai"
api_key = ""
results_per_page = 10
"""1-20 (the web/fast lanes' cap); billed per request, not per row, so pull
more per call when the row flood is wanted."""

search_type: PplxSearchType = "web"
"""The API's latency tier -- ``web`` (default, deeper ranking) or ``fast``
(lower latency over the same index)."""

time_range_support = True
time_range_dict = {"day": "day", "week": "week", "month": "month", "year": "year"}
"""``time_range`` rides ``search_recency_filter`` (the API's relative
publication filter; the ``hour`` tier has no searxng counterpart)."""


def setup(_engine_settings: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (billed API -- create one at https://console.perplexity.ai/project/keys)")
    if search_type not in t.get_args(PplxSearchType):
        raise ValueError(f"search_type '{search_type}' is not supported (one of: web, fast)")
    if not 1 <= results_per_page <= 20:
        raise ValueError("results_per_page must be between 1 and 20")


def request(query: str, params: "OnlineParams"):
    body: dict[str, t.Any] = {"query": query, "max_results": results_per_page}

    if search_type == "fast":
        body["search_type"] = "fast"

    # the ISO 639-1 primary subtag ("en-US" -> "en"); searxng also knows
    # codes the API would 400 on (three-letter ones) -- those ride unfiltered
    lang = (params.get("language") or "").split("-")[0]
    if len(lang) == 2 and lang.isalpha():
        body["search_language_filter"] = [lang]

    recency = time_range_dict.get(params["time_range"] or "")
    if recency:
        body["search_recency_filter"] = recency

    params["url"] = f"{base_url}/search"
    params["method"] = "POST"
    params["headers"]["Authorization"] = f"Bearer {api_key}"
    params["json"] = body


def _published_date(value: str | None):
    if not value:
        return None
    try:
        return parser.parse(value)
    except (parser.ParserError, TypeError, OverflowError):
        return None


def _trim(text: str, limit: int = 400) -> str:
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rstrip() + " …"
    return text


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()

    # the raise-for-status gate upstream already answered the HTTP error
    # ladder (401 invalid key / 429 rate limit -> the suspension ladder);
    # the API never wraps an error in a 200 body
    for item in resp.json().get("results") or []:
        url = item.get("url")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=item.get("title") or url,
                # the query-relevant markdown fragments of the fetched page
                # are the only body the API returns
                content=_trim(item.get("snippet") or ""),
                publishedDate=_published_date(item.get("date")),
            )
        )

    return res
