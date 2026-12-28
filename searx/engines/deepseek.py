# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""DeepSeek Search API -- a Chinese commercial web-search API built for AI
applications (`API docs`_): reranked rows scored on relevance/authority/
freshness over DeepSeek's index, with ``site:``/``lang:``/``after:`` search
syntax honored inside the query.

One endpoint serves both verticals, selected PER INSTANCE by
:py:obj:`deepseek_type` (the doubao pattern -- one instance, one lane, one
category, so a search that selects several categories never runs the engine
twice): ``text`` answers web rows on the *general* category, ``image``
answers ``type=text_to_image`` on the *images* category.  Image rows carry
``image.url`` / ``image.thumbnail_url`` -- temporary DeepSeek links (valid
for 7 days, fetched directly without the API key) -- plus the source page
they were found on.

.. _API docs: https://api-docs.deepseek.com/zh-cn/guides/search/

The engine REQUIRES a paid API key (DeepSeek platform key); every successful
call is billed (5 CNY per 1,000 successful searches -- failures and
empty result sets are NOT billed).

.. code:: yaml

  - name: deepseek
    engine: deepseek
    shortcut: ds
    api_key: "sk-..."
    disabled: false

  - name: deepseek images
    engine: deepseek
    shortcut: dsimg
    deepseek_type: image
    categories: images
    api_key: "sk-..."
    disabled: false

The API has no pagination -- one call answers up to :py:obj:`results_per_page`
rows (the API's cap is 50).  ``time_range`` is expressed through the query
syntax's ``after:`` operator (UTC dates).
"""

import typing as t
from datetime import datetime, timedelta

from dateutil import parser
from searx.exceptions import SearxEngineAPIException
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

DseekType = t.Literal["text", "image"]

about = {
    "website": "https://api-docs.deepseek.com",
    "wikidata_id": None,
    "official_api_documentation": "https://api-docs.deepseek.com/zh-cn/guides/search/",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general"]
# the API has no pagination -- one call, up to `count` rows (cap 50)
paging = False

base_url = "https://api.deepseek.com"
api_key = ""
results_per_page = 10
"""1-50 (the API's cap); billed per call, not per row, so pull more per
call when the row flood is wanted."""

deepseek_type: DseekType = "text"
"""The lane of this instance -- ``text`` (web rows, the default) or ``image``
(text-to-image search).  The image instance declares ``categories: images``
in its settings entry (see the yaml above)."""

time_range_support = True
time_range_dict = {"day": 1, "week": 7, "month": 30, "year": 365}
"""``time_range`` rides the query syntax's ``after:`` operator (UTC date)."""


def setup(_engine_settings: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (billed API -- create one on the DeepSeek platform)")
    if deepseek_type not in t.get_args(DseekType):
        raise ValueError(f"deepseek_type '{deepseek_type}' is not supported (one of: text, image)")
    if not 1 <= results_per_page <= 50:
        raise ValueError("results_per_page must be between 1 and 50")


def request(query: str, params: "OnlineParams"):
    body: dict[str, t.Any] = {"query": query, "count": results_per_page}

    if deepseek_type == "image":
        # the text-to-image lane -- the query rides verbatim (the search
        # syntax, ``after:`` included, is documented for the text type only)
        body["type"] = "text_to_image"
    else:
        # billed the same per call, and the row content feeds the ranker /
        # AI reader where the full text beats a snippet
        body["need_content"] = True
        days = time_range_dict.get(params["time_range"])
        if days:
            after = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
            body["query"] = f"{query} after:{after}"

    params["url"] = f"{base_url}/v1/tools/search"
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
    # ladder (401 invalid key / 402 balance spent / 429 rate limit -> the
    # suspension ladder); this guard only answers an error envelope riding
    # a 200-shaped body
    if isinstance(json_resp.get("error"), dict):
        err = json_resp["error"]
        raise SearxEngineAPIException(f"DeepSeek: {err.get('type') or 'error'} {err.get('message') or ''}".rstrip())

    if json_resp.get("type") in ("text_to_image", "image_to_image"):
        return _image_results(res, json_resp)

    for item in json_resp.get("results") or []:
        url = item.get("url")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=item.get("title") or url,
                # the fetched page content first (need_content), falling
                # back to the card-oriented snippet / model summary
                content=_trim(item.get("content") or item.get("snippet") or item.get("summary") or ""),
                publishedDate=_published_date(item.get("date")),
            )
        )

    return res


def _image_results(res: EngineResults, json_resp: dict[str, t.Any]) -> EngineResults:
    for item in json_resp.get("results") or []:
        url = item.get("url")
        image = item.get("image") or {}
        # `image.url` is the temporary DeepSeek link (may be null), the
        # original page's `originurl` the fallback (may be absent)
        img_src = image.get("url") or image.get("originurl")
        if not url or not img_src:
            continue
        res.add(
            res.types.Image(
                url=url,
                title=item.get("title") or image.get("image_alt") or url,
                content=_trim(item.get("snippet") or item.get("summary") or ""),
                img_src=img_src,
                thumbnail_src=image.get("thumbnail_url") or img_src,
                source=item.get("site_name") or "",
                publishedDate=_published_date(item.get("date")),
            )
        )

    return res
