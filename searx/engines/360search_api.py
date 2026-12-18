# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
# pylint: disable=invalid-name
"""360 Search API -- a commercial web-search API on the 360 AI open
platform (`API docs`_).  ONE GET endpoint serves FIVE tiers selected
through :py:obj:`ref_prom` -- the API's own tier parameter -- each tier
its own engine entry; the default is the traditional-search tier
(title / url / highlighted snippet, the classic shape for searxng's
results page), the AISO (AI Search & Optimization) tiers trade it for
LLM-RAG-oriented rows (AI-re-ranked, dynamically extracted long
``summary_ai`` summaries):

.. _API docs: https://ai.360.com/docs/421760042e0

.. code:: yaml

  - name: 360 search api
    engine: 360search_api
    shortcut: 360api
    api_key: "fk..."
    disabled: false

- ``360so-s1`` (traditional search, the default): organic web rows
- ``aiso-sr`` (base SR): AI-re-ranked rows + AI long summaries
- ``aiso-pro`` (PRO): SR + a curated knowledge base, merged
- ``aiso-max`` (MAX): PRO with LLM query rewriting and internal
  multi-query fan-out
- ``aiso-news``: recent-news rows (thin: query-dependent, a few rows
  per call at best -- verified live)

.. code:: yaml

  - name: 360 search api news
    engine: 360search_api
    shortcut: 360apn
    categories: news
    ref_prom: aiso-news
    api_key: "fk..."
    disabled: false

The public-site scraper keeps ``360search`` -- the API tier is named the
upstream ``yandex_api`` / ``baidu_api`` way.  The engine REQUIRES an API
key; the API has no pagination (no page parameter) -- one call answers
up to :py:obj:`results_per_page` rows via the ``count`` parameter (no
documented cap; observed responses are bounded by the ranker per query).
``time_range`` rides the API's ``fresh_day`` (days); mind the filter is
only partially enforced -- curated-library rows may ride along outside
the window (verified).
"""

import typing as t
import uuid
from datetime import datetime

import searx.utils
from searx.exceptions import SearxEngineAPIException
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

about = {
    "website": "https://ai.360.com",
    "wikidata_id": None,
    "official_api_documentation": "https://ai.360.com/docs/421760042e0",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the API has no pagination -- one call, up to `count` rows
paging = False

base_url = "https://api.360.cn"
api_key = ""
ref_prom = "360so-s1"
"""The API's tier parameter: ``360so-s1`` (traditional search, the
default) / ``aiso-sr`` (base SR) / ``aiso-pro`` / ``aiso-max`` /
``aiso-news``."""
results_per_page = 10
"""The API's documented default (10).  No documented cap -- observed
responses are bounded by the ranker per query, so higher values are
honored when the ranker has the rows."""

time_range_support = True
time_range_dict = {
    "day": 1,
    "week": 7,
    "month": 30,
    "year": 365,
}
"""``time_range`` rides the API's ``fresh_day`` (days).  The filter is
only partially enforced -- curated-library (kvdb) rows may ride along
outside the window."""

_REF_PROMS = ("360so-s1", "aiso-sr", "aiso-pro", "aiso-max", "aiso-news")


def setup(_engine_settings: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (billed API -- create one at https://ai.360.com)")
    if ref_prom not in _REF_PROMS:
        raise ValueError(f"ref_prom '{ref_prom}' is not supported (one of: {', '.join(_REF_PROMS)})")
    if not 1 <= results_per_page <= 50:
        raise ValueError("results_per_page must be between 1 and 50")


def request(query: str, params: "OnlineParams"):
    args = {
        "q": query,
        "ref_prom": ref_prom,
        # a unique per-request id the API wants for tracing
        "sid": uuid.uuid4().hex,
        "count": results_per_page,
    }
    if params["time_range"] in time_range_dict:
        args["fresh_day"] = time_range_dict[params["time_range"]]

    params["url"] = f"{base_url}/v2/mwebsearch?{searx.utils.urlencode(args)}"
    params["headers"]["Authorization"] = f"Bearer {api_key}"


def _published_date(item: dict[str, t.Any]):
    value = item.get("page_time")
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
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
    # ladder (401 invalid key -> the suspension ladder); this guard
    # answers an error errno riding a 200-shaped body
    errno = json_resp.get("errno")
    if errno not in (0, None):
        raise SearxEngineAPIException(f"360 API: {errno} {json_resp.get('message') or ''}".rstrip())

    for item in json_resp.get("items") or []:
        url = item.get("url")
        if not url:
            continue
        # every text field carries <b> highlight marks (verified on
        # 360so-s1's summary_ai too, not only on the AISO tiers' snippet)
        # -- whichever source wins, it goes through the tag stripper
        title = searx.utils.html_to_text(item.get("title") or "")
        summary = searx.utils.html_to_text(item.get("summary_ai") or item.get("summary") or "")
        res.add(
            res.types.MainResult(
                url=url,
                title=title or url,
                content=_trim(summary),
                publishedDate=_published_date(item),
            )
        )

    return res
