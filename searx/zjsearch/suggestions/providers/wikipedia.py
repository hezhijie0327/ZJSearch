# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The rich Wikipedia provider: page rows with description and thumbnail.

The stock wikipedia autocompleter rides the ``opensearch`` API (page
titles only); Wikipedia's REST search answers, per page, the title, the
short ``description`` and a ``thumbnail`` — the entity-like row data.
The locale picks the wiki through the stock backend's own traits mapping
(``engines.wikipedia.traits``), so ``zh-CN`` lands on zh.wikipedia.org and
an unknown locale on en.  The thumbnail stays RAW here — the service
signs it through /image_proxy.
"""

import json
import logging
from urllib.parse import urlencode

from searx import settings
from searx.engines import engines
from searx.network import get as http_get
from searx.zjsearch.suggestions.providers import Row

logger = logging.getLogger(__name__)

_API = "https://{netloc}/w/rest.php/v1/search/page?"
"""The REST search (MediaWiki 1.35+): ``{"pages": [...]}``."""

LIMIT = 10
"""Pages asked per query (the suggest fan-out's own top is the service's)."""


def _netloc(locale: str) -> str:
    """The wiki host for a SearXNG locale (the stock backend's mapping)."""
    traits = engines["wikipedia"].traits
    language = traits.get_language(locale, "en")
    return str(traits.custom["wiki_netloc"].get(language, "en.wikipedia.org"))


def parse(body: str) -> list[Row]:
    """Parse the REST search payload: one row per page, the title as the
    inserted text AND the display title, ``description`` as the subtitle
    and ``thumbnail.url`` as the raw image."""
    try:
        payload = json.loads(body)
    except ValueError:
        return []
    rows: list[Row] = []
    for page in payload.get("pages") or [] if isinstance(payload, dict) else []:
        if not isinstance(page, dict):
            continue
        title = str(page.get("title") or "").strip()
        if not title:
            continue
        row: Row = {"text": title, "title": title}
        description = str(page.get("description") or "").strip()
        if description:
            row["subtitle"] = description
        thumbnail = page.get("thumbnail") if isinstance(page.get("thumbnail"), dict) else {}
        img = str(thumbnail.get("url") or "").strip()
        if img:
            row["img"] = img
        rows.append(row)
    return rows


def fetch(query: str, locale: str) -> list[Row]:
    """Wikipedia's rich page suggestions for the request's wiki."""
    url = _API.format(netloc=_netloc(locale)) + urlencode({"q": query, "limit": LIMIT})
    resp = http_get(
        url,
        timeout=settings["outgoing"]["request_timeout"],
        raise_for_httperror=True,
    )
    return parse(resp.text)