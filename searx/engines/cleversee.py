# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Aliyun CleverSee -- Alibaba Cloud's AI-native search service (the
UnifiedSearch endpoint of the renamed IQS service).

The ONE endpoint reranks an open-domain web recall and answers
``pageItems`` rows (title / link / snippet / publishedTime); searches are
billed per call, credits depend on the search tier.  Activate the service
and create an API key (RAM authorization: ``AliyunIQSFullAccess``) in the
`CleverSee console <https://aisearch.aliyun.com>`_.

.. code:: yaml

  - name: cleversee
    engine: cleversee
    shortcut: cleversee
    api_key: "..."
    disabled: false

The search honours searxng's ``time_range`` option through the API's
``timeRange`` parameter (day/week/month/year).  ``cleversee_engine`` picks
the search tier per instance (the billed credits differ per tier):

.. code:: yaml

  - name: cleversee global
    engine: cleversee
    shortcut: cseg
    cleversee_engine: GlobalBasic
    api_key: "..."
    disabled: false
"""

import typing as t

from dateutil import parser
from searx.result_types import EngineResults
from searx.utils import html_to_text

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams


CleverSeeEngine = t.Literal[
    "Generic",
    "GenericAdvanced",
    "CNLiteBasic",
    "CNAuto",
    "GlobalBasic",
    "GlobalAdvanced",
]

about = {
    "website": "https://aisearch.aliyun.com",
    "wikidata_id": None,
    "official_api_documentation": "https://help.aliyun.com/zh/document_detail/3000049.html",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the API documents no pagination parameter -- one page per query
paging = False

base_url = "https://cloud-iqs.aliyuncs.com"
api_key = ""
results_per_page = 10
"""1-50, passed as ``advancedParams.numResults``; the tiers cap lower
(Generic answers a fixed 10, CNAuto / GlobalAdvanced 1-10) -- dial back
here or per instance when unwanted."""
cleversee_engine: CleverSeeEngine = "Generic"
"""The search tier (the API's ``engineType``): ``Generic`` standard,
``GenericAdvanced`` authoritative-heavy (value-added billing),
``CNLiteBasic`` fast semantic recall, ``CNAuto`` intelligent source
routing for complex queries, ``GlobalBasic`` / ``GlobalAdvanced`` the
global lanes (higher latency)."""

time_range_support = True
time_range_dict = {
    "day": "OneDay",
    "week": "OneWeek",
    "month": "OneMonth",
    "year": "OneYear",
}


def setup(engine_data: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (billed API -- activate CleverSee at https://aisearch.aliyun.com)")
    if cleversee_engine not in t.get_args(CleverSeeEngine):
        raise ValueError(
            f"cleversee_engine '{cleversee_engine}' is not supported (one of: {', '.join(t.get_args(CleverSeeEngine))})"
        )
    if not 1 <= results_per_page <= 50:
        raise ValueError("results_per_page must be between 1 and 50")


def request(query: str, params: "OnlineParams"):
    body: dict[str, t.Any] = {
        "query": query,
        "engineType": cleversee_engine,
        # the free full-text lane (<= 3000 chars): the row text feeds the
        # snippet (trimmed) and the ranker / AI reader -- the 150-char
        # snippet alone is too thin
        "contents": {"mainText": True},
    }
    if cleversee_engine != "GlobalAdvanced":
        # the GlobalAdvanced tier rejects timeRange / advancedParams for now
        if params["time_range"] in time_range_dict:
            body["timeRange"] = time_range_dict[params["time_range"]]
        body["advancedParams"] = {"numResults": results_per_page}

    params["url"] = f"{base_url}/search/unified"
    params["method"] = "POST"
    params["headers"]["Authorization"] = f"Bearer {api_key}"
    params["json"] = body


def _published_date(value: str | None):
    # e.g. "2025-04-27T20:36:04+08:00", or missing
    if not value:
        return None
    try:
        return parser.parse(value)
    except (parser.ParserError, TypeError, OverflowError):
        return None


def _trim(text: str, limit: int = 400) -> str:
    text = html_to_text(text) or ""
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rstrip() + " …"
    return text


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()

    json_resp: dict[str, t.Any] = resp.json()
    # the raise-for-status gate upstream already answered the HTTP error
    # ladder (404 invalid key / 403 not-activated, arrears or
    # unauthorized / 429 throttling -> the suspension ladder); a 200 body
    # without pageItems is simply an empty result
    for item in json_resp.get("pageItems") or []:
        url = item.get("link")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=html_to_text(item.get("title") or "") or url,
                content=_trim(item.get("mainText") or item.get("snippet") or ""),
                # the page's related images (0-3 urls): the first one serves
                # as the result thumbnail (the yuanbao_api pics way)
                thumbnail=next((i for i in item.get("images") or [] if i), ""),
                publishedDate=_published_date(item.get("publishedTime")),
            )
        )

    return res
