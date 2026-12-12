# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The Bilibili provider: plain keyword suggestions.

Bilibili's suggest API answers bare terms (``data.result.tag`` entries
with ``value``/``term`` and an ``<em>``-highlighted ``name``) — no titles,
descriptions or thumbnails — so this is a plain provider: the row
contract's ``text`` only (the highlight markup never reaches the client).
"""

import json
import logging
from urllib.parse import urlencode

from searx import settings
from searx.network import get as http_get
from searx.zjsearch.suggestions.providers import Row

logger = logging.getLogger(__name__)

_API = "https://api.bilibili.com/x/web-interface/suggest?"
"""The suggest endpoint: ``{"data": {"result": {"tag": [...]}}}``."""


def parse(body: str) -> list[Row]:
    """Parse the suggest payload into plain rows (``term`` is the query
    text; ``name`` is the same with an <em> highlight, unused here)."""
    try:
        payload = json.loads(body)
    except ValueError:
        return []
    data = payload.get("data") if isinstance(payload, dict) else None
    result = data.get("result") if isinstance(data, dict) else None
    tags = result.get("tag") if isinstance(result, dict) else None
    rows: list[Row] = []
    for item in tags or [] if isinstance(tags, list) else []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("term") or item.get("value") or "").strip()
        if text:
            rows.append({"text": text})
    return rows


def fetch(query: str, _locale: str) -> list[Row]:
    """Bilibili's keyword suggestions."""
    url = _API + urlencode({"term": query})
    resp = http_get(
        url,
        timeout=settings["outgoing"]["request_timeout"],
        raise_for_httperror=True,
    )
    return parse(resp.text)