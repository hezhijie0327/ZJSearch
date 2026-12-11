# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""StepFun web search.

The `StepFun platform`_ exposes a plain REST web-search endpoint: the query
goes in as ``query`` (an optional ``category`` narrows the vertical --
programming / research / gov / business), the answer comes back as a
``results`` list of title / url / time / snippet records.  Calls are billed
per search; API keys come from the StepFun console.

.. _StepFun platform: https://platform.stepfun.com/docs/zh/api-reference/search/search

.. code:: yaml

  - name: stepfun
    engine: stepfun
    shortcut: step
    api_key: "..."
    disabled: false
"""

import typing as t

from dateutil import parser
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams


about = {
    "website": "https://platform.stepfun.com",
    "wikidata_id": None,
    "official_api_documentation": "https://platform.stepfun.com/docs/zh/api-reference/search/search",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the web-search API documents no pagination parameter -- one page per query
paging = False

base_url = "https://api.stepfun.com"
api_key = ""
result_limit = 20
"""1-20, the API's single-call cap.  The lane cannot paginate and searches
are billed per call, not per result -- pulling max is free; dial back here
or per instance when unwanted."""


def setup(engine_data: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (create one at https://platform.stepfun.com)")
    if not 1 <= result_limit <= 20:
        raise ValueError("result_limit must be between 1 and 20")


def request(query: str, params: "OnlineParams"):
    params["url"] = f"{base_url}/v1/search"
    params["method"] = "POST"
    params["headers"]["Authorization"] = f"Bearer {api_key}"
    # the API's own example pins the charset (CJK queries are the norm here)
    params["headers"]["Content-Type"] = "application/json; charset=utf-8"
    params["json"] = {
        "query": query,
        "n": result_limit,
    }


def _published_date(value: str | None):
    # e.g. "2026-03-20T00:00:00", or missing
    if not value:
        return None
    try:
        return parser.parse(value)
    except (parser.ParserError, TypeError, OverflowError):
        return None


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()

    # the raise-for-status gate upstream already answered the HTTP error
    # ladder (401 invalid key / 429 rate limit); results live on a 200 body
    for item in resp.json().get("results") or []:
        url = item.get("url")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=item.get("title") or url,
                content=item.get("snippet") or "",
                publishedDate=_published_date(item.get("time")),
            )
        )

    return res
