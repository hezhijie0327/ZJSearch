# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AnySearch unified search API -- a gateway that routes each query to web
and vertical data sources by intent, fuses and reranks the rows
(`API docs`_).  This engine rides the parameterless GENERAL lane: query
in, ranked title/url/snippet rows out.  The vertical ``tag``/``params``
surface (``finance.quote`` and friends) needs each capability's parameter
catalog discovered from ``/v1/sub-domains`` first -- out of scope here.

.. _API docs: https://www.anysearch.com/zh/docs/api-endpoints/v1-search

Anonymous calls ride a small daily per-IP allowance (HTTP 402 past it);
an API key replaces it with the account quota (free tier available) --
create one in the `console`_.  The general search has NO date filter (a
date in the query text is not one), and there is no pagination either --
one call answers up to :py:obj:`results_per_page` rows (the API's cap is
10).

.. _console: https://www.anysearch.com/console/api-keys

.. code:: yaml

  - name: anysearch
    engine: anysearch
    shortcut: any
    api_key: "as_sk_..."
    disabled: false

``anysearch_zone`` pins the region lane (``cn`` or ``intl``); unset, the
gateway picks by intent.  The search ``language`` rides the API's
``language`` parameter verbatim (``zh-CN`` / ``en`` shapes).

.. code:: yaml

  - name: anysearch
    engine: anysearch
    shortcut: any
    anysearch_zone: intl
    api_key: "as_sk_..."
    disabled: false
"""

import typing as t

from dateutil import parser
from searx.exceptions import SearxEngineAPIException
from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

AnySearchZone = t.Literal["cn", "intl"]

about = {
    "website": "https://www.anysearch.com",
    "wikidata_id": None,
    "official_api_documentation": "https://www.anysearch.com/zh/docs/api-endpoints/v1-search",
    "use_official_api": True,
    "require_api_key": False,
    "results": "JSON",
}

categories = ["general"]
# the API has no pagination -- one call, up to `results_per_page` rows (cap 10)
paging = False

base_url = "https://api.anysearch.com"
api_key: str = ""
"""Optional API key -- keyless calls ride the small anonymous per-IP
allowance (HTTP 402 once spent)."""

results_per_page = 10
"""1-10 (the API's cap); billed per request, not per row."""

anysearch_zone = ""
"""``cn`` or ``intl`` pins the region lane of this instance; empty
(default) lets the gateway pick by intent."""


def setup(_engine_settings: dict[str, t.Any]):
    if anysearch_zone and anysearch_zone not in t.get_args(AnySearchZone):
        raise ValueError(f"anysearch_zone '{anysearch_zone}' is not supported (one of: cn, intl)")
    if not 1 <= results_per_page <= 10:
        raise ValueError("results_per_page must be between 1 and 10")


def request(query: str, params: "OnlineParams"):
    body: dict[str, t.Any] = {"query": query, "max_results": results_per_page}

    if anysearch_zone:
        body["zone"] = anysearch_zone
    lang = params.get("language")
    if lang and lang != "all":
        body["language"] = lang

    params["url"] = f"{base_url}/v1/search"
    params["method"] = "POST"
    if api_key:
        params["headers"]["Authorization"] = f"Bearer {api_key}"
    params["json"] = body


def _published_date(value: str | None):
    if not value:
        return None
    try:
        # absolute timestamps parse; relative ones ("3 hours ago") degrade
        # to an undated row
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
    # ladder (401 invalid key / 402 quota spent / 429 rate limit -> the
    # suspension ladder); this guard only answers an error envelope riding
    # a 200-shaped body (code -1)
    if json_resp.get("code", 0) != 0:
        raise SearxEngineAPIException(f"AnySearch: {json_resp.get('message') or 'error'}")

    for item in (json_resp.get("data") or {}).get("results") or []:
        url = item.get("url")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                # the title always exists but may be an empty string
                title=item.get("title") or url,
                # the cleaned page content first, the summary as fallback
                # (both fields are optional in the API)
                content=_trim(item.get("content") or item.get("snippet") or ""),
                publishedDate=_published_date(item.get("published_at")),
            )
        )

    return res
