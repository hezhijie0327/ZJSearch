# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The rich Bing provider: entity rows with description and thumbnail.

Bing's ``AS/Suggestions`` JSON marks the entity rows with an ``ext``
object: ``des`` (the description), ``t`` (the display title) and ``im``
(the thumbnail path on www.bing.com).  Plain rows carry only ``q``; both
carry Bing's PUA highlight markers (U+E000/U+E001 around the completed
part), stripped here.

The request NEEDS the browser-fingerprint transport -- ``searx.network``
rides curl_cffi with impersonation (``enable_http3``); a plain HTTP client
gets Bing's 204 bot check.  The thumbnail stays RAW: the service signs it
through /image_proxy (the stock image proxy fetches with the same
transport).
"""

import json
import logging
import random
import string
from urllib.parse import urlencode

from searx import settings
from searx.network import get as http_get
from searx.zjsearch.suggestions.providers import Row

logger = logging.getLogger(__name__)

_API = "https://www.bing.com/AS/Suggestions?"
"""Bing's suggestion endpoint (the stock autocompleter's own)."""

_PUA = ("\ue000", "\ue001")
"""Bing's private-use highlight markers around the completed part."""


def _clean(text: object) -> str:
    """Strip Bing's highlight markers and surrounding whitespace."""
    value = str(text or "")
    for marker in _PUA:
        value = value.replace(marker, "")
    return value.strip()


def parse(body: str) -> list[Row]:
    """Parse the suggestion payload: ``{"s": [{q, ext?}]}`` where the
    entity rows carry ``ext.des`` / ``ext.t`` / ``ext.im``."""
    try:
        payload = json.loads(body)
    except ValueError:
        return []
    rows: list[Row] = []
    for item in payload.get("s") or [] if isinstance(payload, dict) else []:
        if not isinstance(item, dict):
            continue
        text = _clean(item.get("q"))
        if not text:
            continue
        row: Row = {"text": text}
        ext = item.get("ext") if isinstance(item.get("ext"), dict) else {}
        title = _clean(ext.get("t"))
        if title:
            row["title"] = title
        subtitle = _clean(ext.get("des"))
        if subtitle:
            row["subtitle"] = subtitle
        img = str(ext.get("im") or "").strip()
        if img:
            row["img"] = img if img.startswith(("http://", "https://")) else "https://www.bing.com" + img
        rows.append(row)
    return rows


def fetch(query: str, _locale: str) -> list[Row]:
    """Bing's suggestions (the stock endpoint, keeping ``ext``)."""
    # cvid has to be a 32-character uppercase/digit string (Bing's own
    # correlation id, same rule the stock backend uses)
    cvid = "".join(random.choices(string.ascii_uppercase + string.digits, k=32))
    url = _API + urlencode({"qry": query, "csr": 1, "cvid": cvid})
    resp = http_get(
        url,
        timeout=settings["outgoing"]["request_timeout"],
        raise_for_httperror=True,
        enable_http3=True,
    )
    return parse(resp.text)