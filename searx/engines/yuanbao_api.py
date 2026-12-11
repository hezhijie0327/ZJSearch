# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Tencent Yuanbao web search (元宝搜索).

Tencent Cloud's `Yuanbao Search`_ (WSA) REST API: the query goes in as
``Query``, the answer comes back as ``Response.Pages`` -- a list of
double-encoded JSON strings, each holding a title / url / site / date /
passage record.  Searches are billed through the Yuanbao Search service
plan; API keys are created in the `WSA console`_.

.. _Yuanbao Search: https://cloud.tencent.com/document/product/1806
.. _WSA console: https://console.cloud.tencent.com/wsapi/index

.. code:: yaml

  - name: yuanbao search
    engine: yuanbao_api
    shortcut: ybs
    api_key: "sk-..."
    disabled: false

Vertical-result items (``vr: true`` -- weather / stock-quote cards) carry
no regular web-page shape and are skipped.
"""

import typing as t
from json import loads

from dateutil import parser
from searx.exceptions import SearxEngineAPIException
from searx.result_types import EngineResults
from searx.utils import html_to_text

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams


about = {
    "website": "https://cloud.tencent.com/document/product/1806",
    "wikidata_id": None,
    "official_api_documentation": "https://cloud.tencent.com/document/product/1806/130615",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the SearchPro endpoint documents no pagination parameter -- one page per query
paging = False

base_url = "https://api.wsa.cloud.tencent.com"
api_key = ""
result_limit = 20
"""One of the API's ``Cnt`` choices (10/20/30/40/50), unified at 20 across
the paid engines; the lane cannot paginate and searches are billed per call,
not per result -- dial back or up here or per instance when unwanted."""


def setup(engine_data: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (create one at https://console.cloud.tencent.com/wsapi/index)")
    if result_limit not in (10, 20, 30, 40, 50):
        raise ValueError("result_limit must be one of 10, 20, 30, 40, 50")


def request(query: str, params: "OnlineParams"):
    params["url"] = f"{base_url}/SearchPro"
    params["method"] = "POST"
    params["headers"]["Authorization"] = f"Bearer {api_key}"
    params["headers"]["Content-Type"] = "application/json; charset=utf-8"
    params["json"] = {
        "Query": query,
        "Cnt": result_limit,
    }


def _published_date(value: str | None):
    # e.g. "2026/09/15 10:10:00", or missing
    if not value:
        return None
    try:
        return parser.parse(value)
    except (parser.ParserError, TypeError, OverflowError):
        return None


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()

    data = resp.json().get("Response") or {}
    error = data.get("Error")
    if error:
        # Tencent answers service errors inside the 200 body (the
        # raise-for-status gate upstream only sees the HTTP layer)
        raise SearxEngineAPIException(f"{error.get('Code')}: {error.get('Message')}")

    for page in data.get("Pages") or []:
        item = loads(page) if isinstance(page, str) else page
        if item.get("vr"):
            # vertical-result cards (weather / stock quotes) carry no regular
            # web-page shape -- the engine serves web results only
            continue
        url = item.get("url")
        title = item.get("title") or ""
        passage = item.get("passage") or ""
        if not url or not title or not passage:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=title,
                content=html_to_text(passage),
                publishedDate=_published_date(item.get("date")),
            )
        )

    return res
