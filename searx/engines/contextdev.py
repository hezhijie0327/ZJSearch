# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Context.dev Search API -- an agent-first search service covering the
public web, news coverage and scholarly papers (`API docs`_).  One endpoint
(``POST /v1/search``) serves three indexes, selected PER INSTANCE by
:py:obj:`contextdev_index` (the doubao pattern -- one instance, one lane, one
category, so a search that selects several categories never runs the engine
twice): ``web`` answers web pages on the *general* category, ``news``
article coverage on the *news* category and ``scholar`` research papers on
the *science* category (Paper rows, the arxiv/pubmed rendering -- the
paper's own ``self`` entity carries the full-text link when the paper ships
one; a ``mention`` entity describes a referenced record, not this result).

.. _API docs: https://docs.context.dev/search/overview

Basic search works WITHOUT an API key (keyless allowance -- rate limited,
never billed); a key raises the limits and unlocks the monthly free credits.
Searches are billed per 10-result block of the requested
:py:obj:`result_limit` (a limit of 1 costs the same as 10), so pull what the
instance wants per call.

.. code:: yaml

  - name: contextdev
    engine: contextdev
    shortcut: ctx
    disabled: false

  - name: contextdev news
    engine: contextdev
    shortcut: ctxn
    contextdev_index: news
    categories: news
    disabled: false

  - name: contextdev scholar
    engine: contextdev
    shortcut: ctxs
    contextdev_index: scholar
    categories: science
    disabled: false

The API paginates the news/scholar indexes through an opaque
``next_cursor`` -- a token searxng's page-number model cannot derive -- so
every lane answers one page per query (the web index documents exactly
that).  ``time_range`` rides the index ``date`` filter's ``from`` end (UTC
dates); NOTE the service leaves pages/papers of unknown date out of
date-filtered searches -- web is the most affected, the news lane is the
service's own advice for recency-sensitive questions.
"""

import typing as t
from datetime import datetime, timedelta

from dateutil import parser
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams


ContextdevIndex = t.Literal["web", "news", "scholar"]

about = {
    "website": "https://www.context.dev",
    "wikidata_id": None,
    "official_api_documentation": "https://docs.context.dev/search/overview",
    "use_official_api": True,
    "require_api_key": False,
    "results": "JSON",
}

categories = ["general", "web"]
# every lane answers one page per query -- the API paginates news/scholar
# through an opaque cursor that page numbers cannot drive
paging = False

time_range_support = True
time_range_dict = {"day": 1, "week": 7, "month": 30, "year": 365}
"""``time_range`` rides the index ``date`` filter's ``from`` end (UTC)."""

base_url = "https://api.context.dev/v1"
api_key: str = ""
"""Optional API key -- keyless requests ride a rate-limited free allowance."""

result_limit = 10
"""1-100 (the API's per-page cap); billed per 10-result block."""

contextdev_index: ContextdevIndex = "web"
"""The index of this instance -- ``web`` (default), ``news`` or ``scholar``;
see the module docstring."""


def setup(_engine_settings: dict[str, t.Any]):
    if contextdev_index not in t.get_args(ContextdevIndex):
        raise ValueError(f"contextdev_index '{contextdev_index}' is not supported (one of: web, news, scholar)")
    if not 1 <= result_limit <= 100:
        raise ValueError("result_limit must be between 1 and 100")


def request(query: str, params: "OnlineParams"):
    index: dict[str, t.Any] = {"id": contextdev_index}
    days = time_range_dict.get(params["time_range"])
    if days:
        index["date"] = {"from": (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")}

    params["url"] = f"{base_url}/search"
    params["method"] = "POST"
    if api_key:
        params["headers"]["Authorization"] = f"Bearer {api_key}"
    params["json"] = {"query": query, "limit": result_limit, "index": index}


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


def _full_text_kwargs(item: dict[str, t.Any]) -> dict[str, str]:
    """The ``Paper`` full-text fields of the result's own paper record (the
    service pairs ``full_text_url`` and ``full_text_format`` when full text
    is available)."""
    for entity in item.get("entities") or []:
        if entity.get("relation") == "self" and entity.get("type") == "paper":
            url = entity.get("full_text_url") or ""
            fmt = entity.get("full_text_format") or ""
            if url and fmt == "pdf":
                return {"pdf_url": url}
            if url and fmt == "html":
                return {"html_url": url}
            return {}
    return {}


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()

    # the raise-for-status gate upstream already answered the HTTP error
    # ladder (401 invalid key / 429 rate limit); results live on a 200 body
    for item in resp.json().get("results") or []:
        url = item.get("url")
        if not url:
            continue
        content = _trim(item.get("description") or "")
        published = _published_date(item.get("published_at"))
        if contextdev_index == "scholar":
            res.add(
                res.types.Paper(
                    url=url,
                    title=item.get("title") or url,
                    content=content,
                    publishedDate=published,
                    **_full_text_kwargs(item),
                )
            )
        else:
            res.add(
                res.types.MainResult(
                    url=url,
                    title=item.get("title") or url,
                    content=content,
                    publishedDate=published,
                )
            )

    return res
