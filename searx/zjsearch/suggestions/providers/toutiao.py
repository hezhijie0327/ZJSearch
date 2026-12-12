# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The Toutiao provider: plain keyword suggestions.

Toutiao's article suggest API answers bare keywords (``keyword`` +
``wordid``) — no titles, descriptions or thumbnails — so this is a plain
provider: the row contract's ``text`` only.  Kept for its Chinese
suggestion surface; the signature-free endpoint is enough (the
``_signature`` the web app appends is not required).
"""

import json
import logging
from urllib.parse import urlencode

from searx import settings
from searx.network import get as http_get
from searx.zjsearch.suggestions.providers import Row

logger = logging.getLogger(__name__)

_API = "https://www.toutiao.com/2/article/search_sug/?"
"""The article suggest endpoint: ``{"data": [{keyword, info}]}``."""


def parse(body: str) -> list[Row]:
    """Parse the suggest payload into plain rows."""
    try:
        payload = json.loads(body)
    except ValueError:
        return []
    rows: list[Row] = []
    for item in payload.get("data") or [] if isinstance(payload, dict) else []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("keyword") or "").strip()
        if text:
            rows.append({"text": text})
    return rows


def fetch(query: str, _locale: str) -> list[Row]:
    """Toutiao's keyword suggestions."""
    url = _API + urlencode({"keyword": query})
    resp = http_get(
        url,
        timeout=settings["outgoing"]["request_timeout"],
        raise_for_httperror=True,
    )
    return parse(resp.text)