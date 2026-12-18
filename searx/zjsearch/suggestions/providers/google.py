# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The rich Google provider: entity rows with title, kind and thumbnail.

Google's ``client=gws-wiz`` suggest payload carries, per entity
suggestion, ``zh`` (display title), ``zi`` (kind subtitle) and ``zs``
(thumbnail); the stock ``google`` autocompleter keeps only the text.
This provider parses the rich fields into the row contract and leaves the
thumbnail RAW -- the service signs it through /image_proxy.
"""

import json
import logging
import re
import typing as t
from urllib.parse import urlencode

import lxml.html

from searx import settings
from searx.data import ENGINE_TRAITS
from searx.engines import google as google_engine
from searx.enginelib.traits import EngineTraits
from searx.network import get as http_get
from searx.zjsearch.suggestions.providers import Row

logger = logging.getLogger(__name__)

_JSONP_RE = re.compile(r"window\.google\.ac\.h\((.*)\)\s*$", re.S)
"""Google's JSONP wrapper around the payload array."""


def _html_text(markup: str) -> str:
    """The plain text of a suggestion fragment: Google marks the completed
    part with ``<b>`` and ships HTML entities (``O&#39;Hara``)."""
    if not markup:
        return ""
    try:
        return lxml.html.fromstring(f"<span>{markup}</span>").text_content()
    except (lxml.etree.ParserError, ValueError):
        return markup


def _google_params(locale: str) -> dict[str, str]:
    """Google's language parameter for the request's SearXNG locale (the
    same traits ladder the stock ``google`` autocompleter uses)."""
    data = ENGINE_TRAITS.get("google") or {}
    traits = EngineTraits(**data)
    info: dict[str, t.Any] = google_engine.get_google_info({"searxng_locale": locale}, traits)
    return {"hl": str(info["params"]["hl"])}


def parse(body: str) -> list[Row]:
    """Parse the rich ``client=gws-wiz`` JSONP into rows.

    Plain query rows carry ``text`` only (the ``<b>`` highlight is
    stripped); entity rows add ``title`` (``zh``), ``subtitle`` (``zi``)
    and the raw ``img`` (``zs``)."""
    match = _JSONP_RE.search(body)
    if not match:
        return []
    try:
        payload: list[t.Any] = json.loads(match.group(1))
    except ValueError:
        return []

    rows: list[Row] = []
    for item in payload[0] if payload else []:
        if not isinstance(item, list) or not item:
            continue
        text = _html_text(item[0])
        if not text:
            continue
        meta = item[3] if len(item) > 3 and isinstance(item[3], dict) else {}
        row: Row = {"text": text}
        if meta.get("zh"):
            row["title"] = _html_text(meta["zh"])
        if meta.get("zi"):
            row["subtitle"] = _html_text(meta["zi"])
        if meta.get("zs"):
            row["img"] = meta["zs"]
        rows.append(row)
    return rows


def fetch(query: str, locale: str) -> list[Row]:
    """Google's rich suggestions over the same endpoint the stock
    autocompleter uses, keeping the entity metadata it drops."""
    args = urlencode({"q": query, "client": "gws-wiz", **_google_params(locale)})
    resp = http_get(
        "https://www.google.com/complete/search?" + args,
        timeout=settings["outgoing"]["request_timeout"],
        raise_for_httperror=True,
        enable_http3=True,
    )
    return parse(resp.text)