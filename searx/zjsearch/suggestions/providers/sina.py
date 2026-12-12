# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The Sina provider: plain keyword suggestions.

Sina's search suggest API answers bare strings (``{"code", "message",
"data": [keyword, …]}``) — no titles, descriptions or thumbnails — so
this is a plain provider: the row contract's ``text`` only.
"""

import json
import logging
from urllib.parse import urlencode

from searx import settings
from searx.network import get as http_get
from searx.zjsearch.suggestions.providers import Row

logger = logging.getLogger(__name__)

_API = "https://search.sina.com.cn/api/suggest?"
"""The suggest endpoint: ``{"data": ["keyword", …]}``."""


def parse(body: str) -> list[Row]:
    """Parse the suggest payload into plain rows."""
    try:
        payload = json.loads(body)
    except ValueError:
        return []
    rows: list[Row] = []
    for item in payload.get("data") or [] if isinstance(payload, dict) else []:
        text = str(item or "").strip()
        if text:
            rows.append({"text": text})
    return rows


def fetch(query: str, _locale: str) -> list[Row]:
    """Sina's keyword suggestions."""
    url = _API + urlencode({"q": query})
    resp = http_get(
        url,
        timeout=settings["outgoing"]["request_timeout"],
        raise_for_httperror=True,
    )
    return parse(resp.text)