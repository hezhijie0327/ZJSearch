# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The rich Brave provider: entity rows with name, kind and thumbnail.

Brave answers plain strings by default; with ``rich=true`` the same
suggest API answers entity objects instead -- ``q`` (the query),
``name`` (display title), ``desc`` (kind subtitle), ``img`` (thumbnail on
imgs.search.brave.com) and ``logo`` (a brand mark rather than a photo).
The thumbnail stays RAW here -- the service signs it through
/image_proxy.
"""

import json
import logging
from urllib.parse import urlencode

from searx import settings
from searx.network import get as http_get
from searx.zjsearch.suggestions.providers import Row

logger = logging.getLogger(__name__)

_API = "https://search.brave.com/api/suggest?"
"""The suggest endpoint; ``rich=true`` switches rows from strings to
entity objects (the plain call stays the stock backend's shape)."""


def parse(body: str) -> list[Row]:
    """Parse the suggest payload: ``[query, [rows]]`` where a row is a
    plain string or a ``{type, q, name, desc, img, logo}`` entity."""
    try:
        payload = json.loads(body)
    except ValueError:
        return []
    items = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
    rows: list[Row] = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, str):
            if item.strip():
                rows.append({"text": item})
            continue
        if not isinstance(item, dict):
            continue
        text = str(item.get("q") or "").strip()
        if not text:
            continue
        row: Row = {"text": text}
        if item.get("name"):
            row["title"] = str(item["name"])
        if item.get("desc"):
            row["subtitle"] = str(item["desc"])
        if item.get("img"):
            row["img"] = str(item["img"])
        rows.append(row)
    return rows


def fetch(query: str, _locale: str) -> list[Row]:
    """Brave's rich suggestions (the stock backend's endpoint + country
    cookie, asking for the entity shape)."""
    url = _API + urlencode({"q": query, "source": "web", "rich": "true"})
    resp = http_get(
        url,
        cookies={"country": "all"},
        timeout=settings["outgoing"]["request_timeout"],
        raise_for_httperror=True,
        enable_http3=True,
    )
    return parse(resp.text)