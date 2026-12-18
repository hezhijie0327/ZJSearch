# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Moonshot (Kimi) web search.

The `Kimi platform`_ exposes plain REST web-search endpoints alongside its
model APIs: the query goes in as ``text_query``, the answer comes back as a
``search_results`` list of title / url / snippet / date records.  Calls are
billed per search; API keys come from the Kimi console.

.. _Kimi platform: https://platform.kimi.com/docs/guide/best-practices-for-web-search

Two lanes ride the same module (per-instance settings, same response shape):

- *basic* (``POST /v1/tools/search``, the default) -- plain results, no
  time filter (the API accepts a ``time_window`` here but ignores it,
  verified live; the *fetch* lane fetches one known URL and is out of
  scope).
- *pro* (``POST /v1/tools/search_pro``) -- honours searxng's ``time_range``
  through the API's ``time_window``.  Turn it on per instance:

.. code:: yaml

  - name: moonshot
    engine: moonshot
    shortcut: kimi
    api_key: "sk-..."
    disabled: false

  - name: moonshot pro
    engine: moonshot
    shortcut: kimip
    moonshot_lane: pro
    time_range_support: true
    api_key: "sk-..."
    disabled: false

The overseas platform speaks the same API from a different base URL --
override ``base_url`` per instance:

.. code:: yaml

  - name: moonshot
    engine: moonshot
    shortcut: kimi
    base_url: https://api.kimi.ai
    api_key: "sk-..."
"""

import typing as t
from datetime import datetime, timedelta

from dateutil import parser
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams


MoonshotLane = t.Literal["basic", "pro"]

about = {
    "website": "https://platform.kimi.com",
    "wikidata_id": None,
    "official_api_documentation": "https://platform.kimi.com/docs/guide/best-practices-for-web-search",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the web-search API documents no pagination parameter -- one page per query
paging = False
time_range_support = False
"""The *pro* lane turns this on per instance (``time_range_support: true``);
the *basic* lane answers no time filter, so it must stay excluded from
time-filtered searches."""
time_range_dict = {
    "day": 1,
    "week": 7,
    "month": 30,
    "year": 365,
}

base_url = "https://api.moonshot.cn"
"""The CN platform; the overseas deployment (https://api.kimi.ai) overrides
this per instance."""
api_key = ""
result_limit = 20
"""1-20, the API's single-call cap.  The lane cannot paginate and credits
are per search, not per result -- pulling max is free; dial back here or per
instance when unwanted."""
search_timeout = 8
"""Server-side search timeout (``timeout_seconds``, 1-60 s); kept below the
engine's own timeout so the API answers first."""
moonshot_lane: MoonshotLane = "basic"
"""``basic`` (default) or ``pro``; see the module docstring."""


def setup(engine_data: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (create one at https://platform.kimi.com)")
    if moonshot_lane not in t.get_args(MoonshotLane):
        raise ValueError(f"moonshot_lane '{moonshot_lane}' is not supported (one of: basic, pro)")
    if not 1 <= result_limit <= 20:
        raise ValueError("result_limit must be between 1 and 20")
    if not 1 <= search_timeout <= 60:
        raise ValueError("search_timeout must be between 1 and 60")


def _time_window(time_range: str) -> dict[str, str]:
    end = datetime.now()
    start = end - timedelta(days=time_range_dict[time_range])
    return {
        "start": start.strftime("%Y-%m-%d"),
        "end": end.strftime("%Y-%m-%d"),
    }


def request(query: str, params: "OnlineParams"):
    params["url"] = f"{base_url}/v1/tools/{'search_pro' if moonshot_lane == 'pro' else 'search'}"
    params["method"] = "POST"
    params["headers"]["Authorization"] = f"Bearer {api_key}"
    body: dict[str, t.Any] = {
        "text_query": query,
        "limit": result_limit,
        "timeout_seconds": search_timeout,
    }
    if moonshot_lane == "pro" and params.get("time_range") in time_range_dict:
        body["time_window"] = _time_window(params["time_range"])
    params["json"] = body


def _published_date(value: str | None):
    # e.g. "2026-07-17", or an empty string when the source carries no date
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
    for item in resp.json().get("search_results") or []:
        url = item.get("url")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=item.get("title") or url,
                content=item.get("snippet") or "",
                publishedDate=_published_date(item.get("date")),
            )
        )

    return res
