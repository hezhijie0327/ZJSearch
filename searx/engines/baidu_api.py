# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Baidu Search API -- a commercial web-search API served by Baidu's
Qianfan platform (`API docs`_): aggregated rows from Baidu's search
index with per-row relevance and authority scores.  ONE endpoint serves
THREE result lanes through ``resource_type_filter`` -- each lane its own
engine entry via :py:obj:`baidu_api_categ`, like the upstream bocha
module's ``bocha_categ``.  Named after the company's API tier (the
public site scraper keeps ``baidu``), the upstream ``yandex_api`` way:

.. _API docs: https://cloud.baidu.com/doc/qianfan-api/s/Wmbq4z7e5

.. code:: yaml

  - name: baidu api
    engine: baidu_api
    shortcut: baiduapi
    api_key: "bce-v3/..."
    disabled: false

.. code:: yaml

  - name: baidu api images
    engine: baidu_api
    shortcut: baiduapii
    baidu_api_categ: image
    categories: images
    results_per_page: 30
    api_key: "bce-v3/..."
    disabled: false

.. code:: yaml

  - name: baidu api videos
    engine: baidu_api
    shortcut: baiduapiv
    baidu_api_categ: video
    categories: videos
    results_per_page: 10
    api_key: "bce-v3/..."
    disabled: false

The engine REQUIRES an API key (Qianfan platform); every call is billed
(1500 free calls per month, then pay-per-use).  :py:obj:`edition`
selects the product tier -- ``standard`` (default) / ``turbo`` / ``pro``;
the turbo tier serves web rows only (a turbo image/video request
answers HTTP 200 with zero rows -- verified).  The API has no
pagination -- one call answers up to the lane's cap (web 50 / image 30
/ video 10), set through :py:obj:`results_per_page` and validated
against the lane's cap.  ``time_range`` rides the API's
``search_recency_filter``; searxng's ``day`` has no counterpart (the
shortest API filter is a week) and falls through to no filter.
``safe_search`` rides the API's boolean of the same name.
"""

import typing as t

from dateutil import parser
from searx.exceptions import SearxEngineAPIException
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

BaiduApiCateg = t.Literal["web", "image", "video"]

about = {
    "website": "https://cloud.baidu.com/product/qianfan",
    "wikidata_id": None,
    "official_api_documentation": "https://cloud.baidu.com/doc/qianfan-api/s/Wmbq4z7e5",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the API has no pagination -- one call, up to the lane's cap
paging = False

base_url = "https://qianfan.baidubce.com"
api_key = ""
baidu_api_categ: BaiduApiCateg = "web"
"""Which result lane this instance serves through the API's
``resource_type_filter``: the ``web`` rows, the ``image`` rows or the
``video`` rows riding the same endpoint."""
edition = "standard"
"""The API's product tier: ``standard`` (default) / ``turbo`` (enhanced,
web rows only) / ``pro`` (flagship)."""
results_per_page = 50
"""1 up to the lane's cap (web 50 / image 30 / video 10, validated in
:py:obj:`setup`).  Billed per call, not per row, so the web lane's
default pulls the cap."""

time_range_support = True
time_range_dict = {
    "week": "week",
    "month": "month",
    "year": "year",
}
# searxng's "day" has no API counterpart -- the shortest filter is a week

safesearch = True
safe_search_map = {0: False, 1: True, 2: True}
"""The API's single boolean covers searxng's three safe-search levels --
both the moderate and the strict level map onto its stricter filtering
(the kagi module's mapping).  Mind that the filter is aggressive on the
thinner lanes: a video query answering ten rows unfiltered answers zero
rows with the boolean on (verified); the dense web lane keeps its rows."""

_BAIDU_API_CATEGS = ("web", "image", "video")
_EDITIONS = ("standard", "turbo", "pro")
_LANE_CAPS = {"web": 50, "image": 30, "video": 10}


def setup(_engine_settings: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (billed API -- create one on the Qianfan platform)")
    if baidu_api_categ not in _BAIDU_API_CATEGS:
        raise ValueError(
            f"baidu_api_categ '{baidu_api_categ}' is not supported (one of: {', '.join(_BAIDU_API_CATEGS)})"
        )
    if edition not in _EDITIONS:
        raise ValueError(f"edition '{edition}' is not supported (one of: {', '.join(_EDITIONS)})")
    if edition == "turbo" and baidu_api_categ != "web":
        raise ValueError("the turbo edition serves web rows only -- image/video lanes require standard or pro")
    cap = _LANE_CAPS[baidu_api_categ]
    if not 1 <= results_per_page <= cap:
        raise ValueError(f"results_per_page must be between 1 and {cap} for the {baidu_api_categ} lane")


def request(query: str, params: "OnlineParams"):
    body: dict[str, t.Any] = {
        # single-turn query (the API reads the last message's content,
        # caps it at 72 chars server-side)
        "messages": [{"role": "user", "content": query}],
        "edition": edition,
        "resource_type_filter": [{"type": baidu_api_categ, "top_k": results_per_page}],
    }
    if params["time_range"] in time_range_dict:
        body["search_recency_filter"] = time_range_dict[params["time_range"]]
    body["safe_search"] = safe_search_map[params["safesearch"]]

    params["url"] = f"{base_url}/v2/ai_search/web_search"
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
    # ladder (401 invalid key / 429 quota or billing -> the suspension
    # ladder); this guard answers the documented envelope codes riding a
    # 200-shaped body (InternalError / InvalidArgument)
    code = json_resp.get("code")
    if code is not None:
        raise SearxEngineAPIException(f"Baidu API: {code} {json_resp.get('message') or ''}".rstrip())

    rows: list[dict[str, t.Any]] = json_resp.get("references") or []
    if baidu_api_categ == "image":
        _add_image_rows(res, rows)
    elif baidu_api_categ == "video":
        _add_video_rows(res, rows)
    else:
        _add_web_rows(res, rows)

    return res


def _add_web_rows(res: EngineResults, rows: list[dict[str, t.Any]]):
    for item in rows:
        url = item.get("url")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=item.get("title") or url,
                # the fetched content excerpt (<= 2000 chars) first, the
                # card snippet as fallback
                content=_trim(item.get("content") or item.get("snippet") or ""),
                publishedDate=_published_date(item.get("date")),
            )
        )


def _add_image_rows(res: EngineResults, rows: list[dict[str, t.Any]]):
    # image rows carry the source page in url and the image object
    # (url / height / width, all three verified on live rows)
    for item in rows:
        image = item.get("image") or {}
        img_src = image.get("url")
        if not img_src:
            continue
        width, height = image.get("width") or 0, image.get("height") or 0
        res.add(
            res.types.Image(
                url=item.get("url") or img_src,
                title=item.get("title") or "",
                img_src=img_src,
                thumbnail_src=img_src,
                resolution=f"{width} x {height}" if width and height else "",
                publishedDate=_published_date(item.get("date")),
            )
        )


def _add_video_rows(res: EngineResults, rows: list[dict[str, t.Any]]):
    # video rows carry the page url plus a video object whose hover_pic
    # is the thumbnail (the object's own url is empty on live rows);
    # a supported play url gains its player through iframe_src
    for item in rows:
        url = item.get("url")
        if not url:
            continue
        res.add(
            res.types.Video(
                url=url,
                title=item.get("title") or url,
                content=_trim(item.get("content") or item.get("snippet") or ""),
                publishedDate=_published_date(item.get("date")),
                thumbnail=(item.get("video") or {}).get("hover_pic") or "",
            )
        )
