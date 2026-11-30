# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Z.ai (Zhipu) Web Search API -- a commercial web-search API built for AI
applications (`CN API docs`_, `international API docs`_):
aggregated rows from Zhipu's search index (media/publish date carried per
row), served by TWO deployments of the same contract:

.. _CN API docs: https://docs.bigmodel.cn/api-reference/%E5%B7%A5%E5%85%B7-api/%E7%BD%91%E7%BB%9C%E6%90%9C%E7%B4%A2
.. _international API docs: https://docs.z.ai/api-reference/tools/web-search

- the CN open platform (``open.bigmodel.cn``, the module's defaults) with
  the engine tiers ``search_std`` (default) / ``search_pro`` /
  ``search_pro_sogou`` / ``search_pro_quark``
- the international site (``api.z.ai``) with its ``search-prime`` engine

.. code:: yaml

  - name: bigmodel
    engine: zai
    shortcut: bigmodel
    api_key: "<token>"
    disabled: false

.. code:: yaml

  - name: z ai
    engine: zai
    shortcut: zai
    base_url: https://api.z.ai
    search_engine: search-prime
    api_key: "<token>"
    disabled: false

The engine REQUIRES a paid API key; every call is billed.  The API has no
pagination -- one call answers up to :py:obj:`results_per_page` rows (the
API's cap is 50).  ``time_range`` rides the API's ``search_recency_filter``
(day/week/month/year).  ``search_intent`` / ``content_size`` are
CN-platform request fields -- the z.ai docs list neither, so they are only
sent to ``open.bigmodel.cn``.
"""

import typing as t

from dateutil import parser
from searx.exceptions import SearxEngineAPIException
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

about = {
    "website": "https://z.ai/",
    "wikidata_id": None,
    "official_api_documentation": "https://docs.z.ai/api-reference/tools/web-search",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the API has no pagination -- one call, up to `count` rows (cap 50)
paging = False

base_url = "https://open.bigmodel.cn"
"""The contract's host: ``https://open.bigmodel.cn`` (CN) or
``https://api.z.ai`` (international site)."""
api_key = ""
search_engine = "search_std"
"""The API's engine tier: ``search_std`` / ``search_pro`` /
``search_pro_sogou`` / ``search_pro_quark`` on the CN platform,
``search-prime`` on the international site."""
results_per_page = 50
"""1-50, the API's single-call cap is 50.  Billed per call, not per row,
so the default pulls the cap -- dial back here or per instance when the
row flood is unwanted."""

time_range_support = True
time_range_dict = {
    "day": "oneDay",
    "week": "oneWeek",
    "month": "oneMonth",
    "year": "oneYear",
}

_SEARCH_ENGINES = (
    # the union of both deployments' engine enums
    "search_std",
    "search_pro",
    "search_pro_sogou",
    "search_pro_quark",
    "search-prime",
)


def setup(engine_data: dict[str, t.Any]):
    if not api_key:
        raise ValueError(
            "missing api key (billed API -- create one at https://open.bigmodel.cn or https://z.ai)"
        )
    if not 1 <= results_per_page <= 50:
        raise ValueError("results_per_page must be between 1 and 50")
    if search_engine not in _SEARCH_ENGINES:
        raise ValueError(f"search_engine '{search_engine}' is not supported (one of: {', '.join(_SEARCH_ENGINES)})")


def request(query: str, params: "OnlineParams"):
    body: dict[str, t.Any] = {
        "search_query": query,
        "search_engine": search_engine,
        "count": results_per_page,
    }
    if base_url.startswith("https://open.bigmodel.cn"):
        # CN-platform request fields -- the z.ai docs list neither:
        # search_intent: intent recognition costs an extra pass and
        # rewrites the query -- searxng forwards the user's literal query,
        # search directly; content_size: summary-sized content, the row
        # text feeds the snippet (trimmed) and the ranker / AI reader
        body["search_intent"] = False
        body["content_size"] = "high"
    if params["time_range"] in time_range_dict:
        body["search_recency_filter"] = time_range_dict[params["time_range"]]

    params["url"] = f"{base_url}/api/paas/v4/web_search"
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

    json_resp: dict[str, t.Any] = resp.json()
    # the raise-for-status gate upstream already answered the HTTP error
    # ladder (401 invalid key / 400 bad params / 429 rate limit -> the
    # suspension ladder); this guard only answers an error envelope riding
    # a 200-shaped body ({"error": {"code", "message"}})
    if isinstance(json_resp.get("error"), dict):
        err = json_resp["error"]
        raise SearxEngineAPIException(
            f"Z.ai: {err.get('code') or 'error'} {err.get('message') or ''}".rstrip()
        )

    for item in json_resp.get("search_result") or []:
        url = item.get("link")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=item.get("title") or url,
                content=_trim(item.get("content") or ""),
                publishedDate=_published_date(item.get("publish_date")),
            )
        )

    return res
