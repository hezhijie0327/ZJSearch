# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Exa Search API -- a neural web search built for AI applications
(`API docs`_).  One endpoint (``POST /search``) serves the whole index,
focused PER INSTANCE by :py:obj:`exa_category` (the doubao pattern -- one
instance, one lane, one category, so a search that selects several
categories never runs the engine twice): the default ``web`` lane answers
web pages on the *general* category and the ``news`` lane news coverage on
the *news* category.  The news lane rides the API's ``category`` parameter,
which the service marks legacy (its own replacement advice is to describe
the page kind in the query) -- it stays the deterministic news instrument
of today, and both lanes honour the published-date filters.

.. _API docs: https://docs.exa.ai/reference/search

The engine REQUIRES an API key (create one in the `Exa dashboard`_; new
accounts start with free credits).  The search itself is billed per request
by search type; the requested contents highlights are billed per result
page, so the default pulls the standard :py:obj:`result_limit` of 10 rows.

.. _Exa dashboard: https://dashboard.exa.ai/api-keys

.. code:: yaml

  - name: exa
    engine: exa
    shortcut: exa
    disabled: false

  - name: exa news
    engine: exa
    shortcut: exan
    exa_category: news
    categories: news
    disabled: false

The endpoint has no pagination parameter -- one page per query.
``time_range`` rides ``startPublishedDate`` (the cutoff day's midnight
UTC); the API answers only pages it dates, so undated pages drop out of
time-filtered searches.
"""

import typing as t
from datetime import datetime, timedelta

from dateutil import parser
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams


ExaCategory = t.Literal["web", "news"]

about = {
    "website": "https://exa.ai",
    "wikidata_id": None,
    "official_api_documentation": "https://docs.exa.ai/reference/search",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the endpoint carries no pagination parameter -- one page per query
paging = False

safesearch = True
"""The API's ``moderation`` is a boolean -- preference levels 1/2 both turn
it on, only ``0`` (off) leaves it out."""

time_range_support = True
time_range_dict = {"day": 1, "week": 7, "month": 30, "year": 365}
"""``time_range`` rides ``startPublishedDate`` (UTC midnight of the cutoff
day)."""

base_url = "https://api.exa.ai"
api_key = ""
result_limit = 10
"""1-100 (the API's cap); the search is billed per request, the highlights
per result page."""

exa_category: ExaCategory = "web"
"""The lane of this instance -- ``web`` (default) or ``news``; see the
module docstring."""


def setup(_engine_settings: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (create one at https://dashboard.exa.ai/api-keys)")
    if exa_category not in t.get_args(ExaCategory):
        raise ValueError(f"exa_category '{exa_category}' is not supported (one of: web, news)")
    if not 1 <= result_limit <= 100:
        raise ValueError("result_limit must be between 1 and 100")


def request(query: str, params: "OnlineParams"):
    # type: auto is the service's balanced default (the low-cost lite lane
    # restricts the accepted parameter set); highlights over the query come
    # back query-relevant and bounded
    body: dict[str, t.Any] = {
        "query": query,
        "type": "auto",
        "numResults": result_limit,
        "contents": {"highlights": {"maxCharacters": 500}},
    }
    if exa_category == "news":
        body["category"] = "news"
    if params["safesearch"]:
        body["moderation"] = True
    days = time_range_dict.get(params["time_range"])
    if days:
        cutoff = datetime.utcnow() - timedelta(days=days)
        body["startPublishedDate"] = cutoff.strftime("%Y-%m-%dT00:00:00Z")

    params["url"] = f"{base_url}/search"
    params["method"] = "POST"
    params["headers"]["x-api-key"] = api_key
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
    # ladder (401 invalid key / 402 credits spent / 429 rate limit); the
    # error envelope never rides a 200 body -- results do
    for item in resp.json().get("results") or []:
        url = item.get("url")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=item.get("title") or url,
                content=_trim(" ".join(item.get("highlights") or [])),
                thumbnail=item.get("image") or "",
                author=item.get("author") or "",
                publishedDate=_published_date(item.get("publishedDate")),
            )
        )

    return res
