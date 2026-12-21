# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Aliyun CleverSee -- Alibaba Cloud's AI-native search service (the
UnifiedSearch endpoint of the renamed IQS service).

The ONE endpoint reranks an open-domain web recall and answers
``pageItems`` rows (title / link / snippet / publishedTime); searches are
billed per call, credits depend on the search tier.  Activate the service
and create an API key (RAM authorization: ``AliyunIQSFullAccess``) in the
`CleverSee console <https://aisearch.aliyun.com>`_.

.. code:: yaml

  - name: cleversee
    engine: cleversee
    shortcut: cleversee
    api_key: "..."
    disabled: false

The search honours searxng's ``time_range`` option through the API's
``timeRange`` parameter (day/week/month/year).  ``cleversee_engine`` picks
the search tier per instance (the billed credits differ per tier):

.. code:: yaml

  - name: cleversee global
    engine: cleversee
    shortcut: cseg
    cleversee_engine: GlobalBasic
    api_key: "..."
    disabled: false

A second instance serves the IMAGE lane through the ``multimodal``
endpoint -- ``imageItems`` rows (imageUrl / hostPageUrl / width / height),
like the upstream bocha module's ``bocha_categ``.  The lane is
text-to-image only: the API carries no timeRange (exclude it from
time-filtered searches with a per-instance ``time_range_support:
false``), its ``numResults`` caps at 30, and it answers its own engine
tiers through ``cleversee_multimodal_engine`` -- ``MultimodalSpeed``
(~300 ms, the default) or ``MultimodalSpeedAdvanced`` (~3 s, better
recall; raise the client timeout above 6 s on that tier):

.. code:: yaml

  - name: cleversee images
    engine: cleversee
    shortcut: csi
    cleversee_categ: image
    time_range_support: false
    categories: images
    api_key: "..."
    disabled: false
"""

import typing as t

from dateutil import parser
from searx.result_types import EngineResults
from searx.utils import html_to_text

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams


CleverSeeCateg = t.Literal["text", "image"]
# the union of both deployments' engine enums: the CN console speaks
# CNLiteBasic / CNAuto / GlobalBasic / GlobalAdvanced, the international
# one speaks LiteAdvanced / Deep
CleverSeeEngine = t.Literal[
    "Generic",
    "GenericAdvanced",
    "CNLiteBasic",
    "CNAuto",
    "GlobalBasic",
    "GlobalAdvanced",
    "LiteAdvanced",
    "Deep",
]
CleverSeeMultimodalEngine = t.Literal["MultimodalSpeed", "MultimodalSpeedAdvanced"]

about = {
    "website": "https://aisearch.aliyun.com",
    "wikidata_id": None,
    "official_api_documentation": "https://help.aliyun.com/zh/document_detail/3000049.html",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["general", "web"]
# the API documents no pagination parameter -- one page per query
paging = False

base_url = "https://cloud-iqs.aliyuncs.com"
api_key = ""
results_per_page = 20
"""Passed as ``advancedParams.numResults`` -- an upper bound, not an exact
count (Generic answers a fixed 10 whatever it asks).  The lane caps differ
(text 1-50, image 1-30, validated in :py:obj:`setup`); searches are billed
per call, not per result -- 20 rides the paid-engine convention (unified
at 20 across the fork's billed engines), dial back here or per instance
when unwanted."""
cleversee_categ: CleverSeeCateg = "text"
"""Which result lane this instance serves: the ``pageItems`` web rows
(default) or the ``imageItems`` riding the ``multimodal`` endpoint."""
cleversee_engine: CleverSeeEngine = "Generic"
"""The text lane's search tier (the unified endpoint's ``engineType``):
``Generic`` standard, ``GenericAdvanced`` authoritative-heavy (value-added
billing), ``CNLiteBasic`` fast semantic recall and ``CNAuto`` intelligent
source routing on the CN deployment, ``LiteAdvanced`` (semantic lite) /
``Deep`` (complex queries) on the international one, ``GlobalBasic`` /
``GlobalAdvanced`` the CN deployment's global lanes (higher latency)."""
cleversee_multimodal_engine: CleverSeeMultimodalEngine = "MultimodalSpeed"
"""The image lane's search tier (the multimodal endpoint's
``engineType``): ``MultimodalSpeed`` (~300 ms, the default) or
``MultimodalSpeedAdvanced`` (better recall, ~3 s)."""

time_range_support = True
time_range_dict = {
    "day": "OneDay",
    "week": "OneWeek",
    "month": "OneMonth",
    "year": "OneYear",
}

_LANE_CAPS = {"text": 50, "image": 30}
"""The API's per-lane ``advancedParams.numResults`` caps (the multimodal
one answers HTTP 400 beyond 30)."""


def setup(engine_data: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (billed API -- activate CleverSee at https://aisearch.aliyun.com)")
    if cleversee_categ not in t.get_args(CleverSeeCateg):
        raise ValueError(f"cleversee_categ '{cleversee_categ}' is not supported (one of: text, image)")
    if cleversee_engine not in t.get_args(CleverSeeEngine):
        raise ValueError(
            f"cleversee_engine '{cleversee_engine}' is not supported (one of: {', '.join(t.get_args(CleverSeeEngine))})"
        )
    if cleversee_multimodal_engine not in t.get_args(CleverSeeMultimodalEngine):
        raise ValueError(
            f"cleversee_multimodal_engine '{cleversee_multimodal_engine}' is not supported"
            f" (one of: {', '.join(t.get_args(CleverSeeMultimodalEngine))})"
        )
    cap = _LANE_CAPS[cleversee_categ]
    if not 1 <= results_per_page <= cap:
        raise ValueError(f"results_per_page must be between 1 and {cap} for the {cleversee_categ} lane")


def request(query: str, params: "OnlineParams"):
    body: dict[str, t.Any] = {"query": query}
    if cleversee_categ == "image":
        # the multimodal lane: images only, no time filter (the API has no
        # timeRange) -- deployments exclude it from time-filtered searches
        # with a per-instance time_range_support: false
        body["engineType"] = cleversee_multimodal_engine
        body["advancedParams"] = {"numResults": str(results_per_page)}
        params["url"] = f"{base_url}/search/multimodal"
    else:
        body["engineType"] = cleversee_engine
        # the free full-text lane (<= 3000 chars): the row text feeds the
        # snippet (trimmed) and the ranker / AI reader -- the 150-char
        # snippet alone is too thin
        body["contents"] = {"mainText": True}
        if cleversee_engine != "GlobalAdvanced":
            # the GlobalAdvanced tier rejects timeRange / advancedParams for now
            if params["time_range"] in time_range_dict:
                body["timeRange"] = time_range_dict[params["time_range"]]
            body["advancedParams"] = {"numResults": str(results_per_page)}
        params["url"] = f"{base_url}/search/unified"

    # advancedParams is a map<string, string> -- the server parses the
    # values as strings (the multimodal doc's SDK note)
    params["method"] = "POST"
    params["headers"]["Authorization"] = f"Bearer {api_key}"
    params["json"] = body


def _published_date(value: str | None):
    # e.g. "2025-04-27T20:36:04+08:00", or missing
    if not value:
        return None
    try:
        return parser.parse(value)
    except (parser.ParserError, TypeError, OverflowError):
        return None


def _trim(text: str, limit: int = 400) -> str:
    text = html_to_text(text) or ""
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rstrip() + " …"
    return text


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()

    json_resp: dict[str, t.Any] = resp.json()
    # the raise-for-status gate upstream already answered the HTTP error
    # ladder (404 invalid key / 403 not-activated, arrears or
    # unauthorized / 429 throttling -> the suspension ladder); a 200 body
    # without pageItems is simply an empty result
    if cleversee_categ == "image":
        _add_image_rows(res, json_resp.get("imageItems") or [])
    else:
        _add_web_rows(res, json_resp.get("pageItems") or [])

    return res


def _add_web_rows(res: EngineResults, items: list[dict[str, t.Any]]):
    for item in items:
        url = item.get("link")
        if not url:
            continue
        res.add(
            res.types.MainResult(
                url=url,
                title=html_to_text(item.get("title") or "") or url,
                content=_trim(item.get("mainText") or item.get("snippet") or ""),
                # the page's related images (0-3 urls): the first one serves
                # as the result thumbnail (the yuanbao_api pics way)
                thumbnail=next((i for i in item.get("images") or [] if i), ""),
                publishedDate=_published_date(item.get("publishedTime")),
            )
        )


def _add_image_rows(res: EngineResults, items: list[dict[str, t.Any]]):
    for item in items:
        img_src = item.get("imageUrl")
        if not img_src:
            continue
        width, height = item.get("width") or 0, item.get("height") or 0
        res.add(
            res.types.Image(
                url=item.get("hostPageUrl") or img_src,
                title=html_to_text(item.get("title") or "") or img_src,
                img_src=img_src,
                thumbnail_src=img_src,
                resolution=f"{width} x {height}" if width and height else "",
                publishedDate=_published_date(item.get("publishedTime")),
            )
        )
