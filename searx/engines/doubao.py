# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Doubao (ByteDance) web search -- the volcengine Networked Search Global API.

The `Doubao search`_ endpoint takes the query in as ``Query`` and answers
with a ``Result.Documents`` list whose ``Snippet`` mixes text and image
fragments.  Searches are billed per call (a monthly free tier of 500 calls
rides along); API keys are created in the `volcengine console`_.

.. _Doubao search: https://docs.volcengine.com/docs/87772/2272949
.. _volcengine console: https://console.volcengine.com/search-infinity/api-key?tab=post_paid

Two lanes ride the same module (per-instance settings), and each speaks one
of the two API versions -- the same API key serves both (verified live) and
the price is the same, so the default rides the stronger *custom* product:

- *custom* (``POST /search_api/web_search``, the default) -- ``Count`` caps
  at 50 on web / 5 on image, a dedicated ``TimeRange`` parameter carries all
  four tiers including a real year, and the results answer the 500-1000-char
  ``Summary`` (the query-relevant digest, stronger than the 200-char
  ``Snippet``).  An ``Industry`` vertical filter (finance / game / health /
  gov) rides per instance.
- *global* (``POST /search_api/global_search``) -- ``DocCount`` caps at 20,
  ``time_range`` rides the web query-syntax ``recency:N`` days (1-30, so no
  year tier); the *visual* lane (image-as-query) needs an image input the
  engine framework does not carry and is out of scope.

.. code:: yaml

  - name: doubao
    engine: doubao
    shortcut: doubao
    api_key: "..."
    disabled: false

  - name: doubao images
    engine: doubao
    shortcut: doubi
    doubao_type: image
    result_limit: 5
    categories: images
    api_key: "..."
    disabled: false

  - name: doubao global
    engine: doubao
    shortcut: doug
    doubao_version: global
    api_key: "..."
    disabled: false
"""

import typing as t

from dateutil import parser
from searx.exceptions import SearxEngineAPIException
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams


DoubaoType = t.Literal["web", "image"]
DoubaoVersion = t.Literal["global", "custom"]
DoubaoIndustry = t.Literal["finance", "game", "health", "gov"]

about = {
    "website": "https://www.volcengine.com/product/networked-search",
    "wikidata_id": None,
    "official_api_documentation": "https://docs.volcengine.com/docs/87772/2272949",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# neither endpoint documents a pagination parameter -- one page per query
paging = False
time_range_support = True

base_url = "https://open.feedcoopapi.com"
api_key = ""
result_limit = 20
"""The per-instance result count, capped by the version (global: 20
whatever the type; custom: 50 on web, 5 on image).  Searches are billed per
call, not per result -- dial back here or per instance when unwanted."""
doubao_type: DoubaoType = "web"
"""``web`` (text search, the default) or ``image`` (text-to-image search)."""
doubao_version: DoubaoVersion = "custom"
"""``custom`` (web_search, the default -- same price, stronger product: the
Summary digest, a real year time tier, a 50-result web cap and the Industry
filter) or ``global`` (global_search; DocCount caps at 20, time_range rides
the recency query syntax)."""
doubao_industry: DoubaoIndustry | str = ""
"""Custom-version vertical search -- ``finance`` / ``game`` / ``health`` /
``gov``; empty (the default) searches everything.  Ignored on the global
version."""

time_range_dict_global = {
    "day": 1,
    "week": 7,
    "month": 30,
}
"""Global version: the web query-syntax ``recency:N`` days -- the API
accepts 1-30, so the year tier maps to nothing (the engine still joins
time-filtered searches, it just answers them unfiltered)."""
time_range_dict_custom = {
    "day": "OneDay",
    "week": "OneWeek",
    "month": "OneMonth",
    "year": "OneYear",
}
"""Custom version: the dedicated ``TimeRange`` parameter, all four tiers."""


def _result_cap() -> int:
    if doubao_version == "global":
        return 20
    return 50 if doubao_type == "web" else 5


def setup(engine_data: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (create one at https://console.volcengine.com/search-infinity/api-key?tab=post_paid)")
    if doubao_type not in t.get_args(DoubaoType):
        raise ValueError(f"doubao_type '{doubao_type}' is not supported (one of: web, image)")
    if doubao_version not in t.get_args(DoubaoVersion):
        raise ValueError(f"doubao_version '{doubao_version}' is not supported (one of: global, custom)")
    if doubao_industry and doubao_version != "custom":
        raise ValueError("doubao_industry requires the custom version")
    if doubao_industry and doubao_industry not in t.get_args(DoubaoIndustry):
        raise ValueError(
            f"doubao_industry '{doubao_industry}' is not supported (one of: finance, game, health, gov)"
        )
    if not 1 <= result_limit <= _result_cap():
        raise ValueError(f"result_limit must be between 1 and {_result_cap()} ({doubao_version}/{doubao_type})")


def request(query: str, params: "OnlineParams"):
    params["method"] = "POST"
    params["headers"]["Authorization"] = f"Bearer {api_key}"
    time_range = params.get("time_range")
    if doubao_version == "custom":
        body: dict[str, t.Any] = {
            "SearchType": doubao_type,
            "Query": query,
            "Count": result_limit,
            # keep only results that carry a landing page
            "Filter": {"NeedUrl": True},
        }
        if time_range in time_range_dict_custom:
            body["TimeRange"] = time_range_dict_custom[time_range]
        if doubao_industry:
            body["Industry"] = doubao_industry
        params["url"] = f"{base_url}/search_api/web_search"
    else:
        body = {
            "SearchType": doubao_type,
            "Query": query,
            "DocCount": result_limit,
        }
        if time_range in time_range_dict_global:
            # the recency syntax rides the query string (web lane only)
            body["Query"] = f"{query} recency:{time_range_dict_global[time_range]}"
        params["url"] = f"{base_url}/search_api/global_search"
    params["json"] = body


def _published_date(value: str | None):
    # e.g. "2026-10-06T00:00:00+08:00", or missing; the image lanes also
    # answer "1970-01-01T08:00:00+08:00" as a no-date placeholder
    if not value:
        return None
    try:
        parsed = parser.parse(value)
    except (parser.ParserError, TypeError, OverflowError):
        return None
    return parsed if parsed.year > 1970 else None


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()

    data = resp.json()
    error = (data.get("ResponseMetadata") or {}).get("Error")
    if error:
        # volcengine answers service errors inside the 200 body (the
        # raise-for-status gate upstream only sees the HTTP layer)
        raise SearxEngineAPIException(f"{error.get('Code')}: {error.get('Message')}")
    result = data.get("Result") or {}
    if result.get("ErrorCode"):
        raise SearxEngineAPIException(f"{result['ErrorCode']}: {result.get('ErrorMsg')}")

    if doubao_version == "custom":
        if doubao_type == "image":
            _custom_image_results(res, result.get("ImageResults") or [])
        else:
            _custom_web_results(res, result.get("WebResults") or [])
    else:
        for doc in result.get("Documents") or []:
            if doubao_type == "image":
                _image_results(res, doc)
            else:
                _web_result(res, doc)

    return res


def _custom_web_results(res: EngineResults, items: list[dict[str, t.Any]]):
    for item in items:
        url = item.get("Url")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=item.get("Title") or url,
                # the Summary is the query-relevant digest (500-1000 chars),
                # the Snippet is a 200-char list display line
                content=item.get("Summary") or item.get("Snippet") or "",
                thumbnail=next(
                    (i.get("ImageUrl") or "" for i in item.get("InlineImages") or []), ""
                ),
                publishedDate=_published_date(item.get("PublishTime")),
            )
        )


def _custom_image_results(res: EngineResults, items: list[dict[str, t.Any]]):
    for item in items:
        image = item.get("Image") or {}
        img_url = image.get("Url")
        if not img_url:
            continue
        width, height = image.get("Width") or "", image.get("Height") or ""
        res.add(
            res.types.Image(
                url=item.get("Url") or img_url,
                title=item.get("Title") or img_url,
                content=(image.get("Features") or {}).get("Description") or "",
                img_src=img_url,
                # the custom image lane carries no thumbnail ladder
                resolution=f"{width}x{height}" if width and height else "",
                publishedDate=_published_date(item.get("PublishTime")),
            )
        )


def _web_result(res: EngineResults, doc: dict[str, t.Any]):
    url = doc.get("Url")
    if not url:
        return
    texts: list[str] = []
    thumbnail = ""
    for snippet in doc.get("Snippet") or []:
        if snippet.get("Type") == "text" and snippet.get("Text"):
            texts.append(snippet["Text"])
        elif snippet.get("Type") == "image":
            thumbnail = thumbnail or (snippet.get("Image") or {}).get("ImageUrl") or ""
    res.add(
        res.types.MainResult(
            url=url,
            title=doc.get("Title") or url,
            content=" ".join(texts),
            thumbnail=thumbnail,
            publishedDate=_published_date((doc.get("DocumentInfo") or {}).get("PublishTime")),
        )
    )


def _image_results(res: EngineResults, doc: dict[str, t.Any]):
    # one result per image snippet: each carries its own full image URL and
    # the thumbnail ladder (Tiny/Small/Medium/Large)
    for snippet in doc.get("Snippet") or []:
        image = snippet.get("Image") or {}
        img_url = image.get("ImageUrl")
        if not img_url:
            continue
        thumbs = image.get("ThumbnailUrl") or {}
        width, height = image.get("Width") or "", image.get("Height") or ""
        res.add(
            res.types.Image(
                url=doc.get("Url") or img_url,
                title=doc.get("Title") or image.get("Alt") or doc.get("Url") or "",
                content=image.get("Alt") or "",
                img_src=img_url,
                thumbnail_src=thumbs.get("Small") or thumbs.get("Tiny") or "",
                resolution=f"{width}x{height}" if width and height else "",
            )
        )
