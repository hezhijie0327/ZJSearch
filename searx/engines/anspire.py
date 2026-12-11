# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Anspire AI Search (standard) -- a commercial web-search API on the
Anspire token hub (`API docs`_): aggregated rows over CN / overseas
indexes, selected per call through the ``region_mode`` switch.  The ONE
endpoint serves THREE result lanes, each its own engine entry through
:py:obj:`anspire_categ`, like the upstream bocha module's ``bocha_categ``:

.. _API docs: https://maas.anspire.cn/docs

.. code:: yaml

  - name: anspire
    engine: anspire
    shortcut: anspire
    api_key: "sk-..."
    disabled: false

.. code:: yaml

  - name: anspire images
    engine: anspire
    shortcut: anspirei
    anspire_categ: image
    categories: images
    api_key: "sk-..."
    disabled: false

.. code:: yaml

  - name: anspire videos
    engine: anspire
    shortcut: anspirev
    anspire_categ: video
    categories: videos
    api_key: "sk-..."
    disabled: false

:py:obj:`anspire_pro` switches the instance onto the premium endpoint
(``/api/ntsearch/prosearch``): the same web rows over the
pro index, billed per call like the standard.  The PRO API has NO
``search_type`` (web rows only) and NO overseas-only region -- its
``region_mode`` reads ``0`` = CN, ``1`` = CN+overseas mixed:

.. code:: yaml

  - name: anspire pro
    engine: anspire
    shortcut: anspirepro
    anspire_pro: true
    api_key: "sk-..."
    disabled: false

The engine REQUIRES a paid API key (token-hub credits); every call is
billed.  The API has no pagination -- one call answers up to
:py:obj:`results_per_page` rows (the documented ``top_k`` values are
10/20/30/40/50).  searxng's ``time_range`` is NOT supported: the API's
``FromTime``/``ToTime`` accept a DATE-ONLY value but verifiably ignore it
(rows older than ``FromTime`` come back), and the docs' datetime form
(``2025-01-01 00:00:00``, either query encoding) 500s an otherwise
healthy query -- documented here so a future fix is noticed.
"""

import typing as t
from urllib.parse import urlencode

from dateutil import parser
from searx.exceptions import SearxEngineAPIException
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

AnspireCateg = t.Literal["web", "image", "video"]

about = {
    "website": "https://maas.anspire.cn",
    "wikidata_id": None,
    "official_api_documentation": "https://maas.anspire.cn/docs",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the API has no pagination -- one call, up to `top_k` rows
paging = False

base_url = "https://plugin.anspire.cn"
api_key = ""
anspire_categ: AnspireCateg = "web"
"""Which result lane this instance serves: the ``web`` / ``video`` rows
(same row shape) or the ``image`` rows riding the same endpoint."""
anspire_pro = False
"""Use the premium endpoint (``/api/ntsearch/prosearch``):
web rows only -- the PRO API has no ``search_type``, so the image/video
lanes require the standard endpoint."""
region_mode = 0
"""The API's retrieval-area switch: ``0`` = CN indexes (default),
``1`` = overseas, ``2`` = mixed."""
results_per_page = 50
"""The API's ``top_k`` -- documented values 10/20/30/40/50.  Billed per
call, not per row, so the default pulls the cap -- dial back here or per
instance when the row flood is unwanted."""

_ANSPIRE_CATEGS = ("web", "image", "video")
_REGION_MODES = (0, 1, 2)
# the PRO API has no overseas-only region -- its "1" already means mixed
_PRO_REGION_MODES = (0, 1)
_TOP_K = (10, 20, 30, 40, 50)


def setup(_engine_settings: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (billed API -- create one at https://maas.anspire.cn)")
    region_modes = _PRO_REGION_MODES if anspire_pro else _REGION_MODES
    if anspire_categ not in _ANSPIRE_CATEGS:
        raise ValueError(f"anspire_categ '{anspire_categ}' is not supported (one of: {', '.join(_ANSPIRE_CATEGS)})")
    if anspire_pro and anspire_categ != "web":
        raise ValueError("anspire_pro serves web rows only -- the image/video lanes require the standard endpoint")
    if region_mode not in region_modes:
        raise ValueError(f"region_mode '{region_mode}' is not supported (one of: {', '.join(map(str, region_modes))})")
    if results_per_page not in _TOP_K:
        raise ValueError(
            f"results_per_page '{results_per_page}' is not supported (one of: {', '.join(map(str, _TOP_K))})"
        )


def request(query: str, params: "OnlineParams"):
    # an empty result set rides HTTP 500 with a JSON {"detail": ...}
    # envelope -- keep the body and read it in response()
    params["raise_for_httperror"] = False

    args: dict[str, t.Any] = {
        "query": query,
        "region_mode": region_mode,
        "top_k": results_per_page,
    }
    if not anspire_pro:
        # the PRO endpoint ignores search_type (web rows only) -- sending
        # it verifiably pollutes the pro results, leave it off
        args["search_type"] = anspire_categ
    endpoint = "prosearch" if anspire_pro else "search"
    params["url"] = f"{base_url}/api/ntsearch/{endpoint}?{urlencode(args)}"
    params["headers"]["Authorization"] = f"Bearer {api_key}"


def _detail(resp: "SXNG_Response") -> str:
    try:
        detail = resp.json().get("detail")
    except ValueError:  # a non-JSON error body (proxy page, ...) -- show the raw text head
        return (resp.text or "")[:200]
    return detail if isinstance(detail, str) else ""


def _is_empty_hit(detail: str) -> bool:
    # the API's two observed shapes for "the search ran clean, zero rows":
    # an English one, and a CN one carrying the marker the second match
    # greps for (the CN message's own trailing words)
    lowered = detail.lower()
    return "no valid search results" in lowered or "无结果" in detail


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

    if resp.status_code != 200:
        detail = _detail(resp)
        if resp.status_code == 500 and _is_empty_hit(detail):
            # an empty result set is an honest zero, not an engine error
            return res
        raise SearxEngineAPIException(f"Anspire: HTTP {resp.status_code} {detail}".rstrip())

    rows: list[dict[str, t.Any]] = resp.json().get("results") or []
    if anspire_categ == "image":
        _add_image_rows(res, rows)
    elif anspire_categ == "video":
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
                content=_trim(item.get("content") or ""),
                publishedDate=_published_date(item.get("date")),
            )
        )


def _add_video_rows(res: EngineResults, rows: list[dict[str, t.Any]]):
    # the video lane shares the web row shape but rides the Video result
    # type: videos.html renders it, and a supported play url (bilibili,
    # youtube, ...) gains its embedded player through iframe_src
    for item in rows:
        url = item.get("url")
        if not url:
            continue
        res.add(
            res.types.Video(
                url=url,
                title=item.get("title") or url,
                content=_trim(item.get("content") or ""),
                publishedDate=_published_date(item.get("date")),
            )
        )


def _add_image_rows(res: EngineResults, rows: list[dict[str, t.Any]]):
    # image rows carry id / title / image / date -- no source page, the
    # image url is both lanes (like bocha's fallback)
    for item in rows:
        img_src = item.get("image")
        if not img_src:
            continue
        res.add(
            res.types.Image(
                url=img_src,
                title=item.get("title") or "",
                img_src=img_src,
                thumbnail_src=img_src,
                publishedDate=_published_date(item.get("date")),
            )
        )
