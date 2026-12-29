# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Context7 Search API -- Upstash's indexed documentation search for AI
applications (`API docs`_): one request picks the relevant libraries off
the Context7 index and returns the best code and info snippets together
with links to their source pages.

.. _API docs: https://context7.com/docs

The engine REQUIRES an API key (create one on context7.com -- the same key
serves the hosted MCP server; the free tier allows 1,000 calls per month).
The REST endpoint answers prompt-ready plain text by default -- ``type=json``
returns the structured snippets, split into ``codeSnippets`` (code examples,
emitted as `Code` results with the snippet's language) and ``infoSnippets``
(prose, MainResult); both carry a 1-based ``rank`` across the two lists,
which the engine merges in rank order.  A query matching no documentation
answers 404 ``no_documentation_found`` and rides the normal error ladder.

.. code:: yaml

  - name: context7
    engine: context7
    shortcut: c7
    disabled: false

The endpoint has no pagination parameter -- one page per query, and no
date filter.
"""

import typing as t
from urllib.parse import urlencode

from searx.result_types import EngineResults
from searx.result_types.code import is_valid_language

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

about = {
    "website": "https://context7.com",
    "wikidata_id": None,
    "official_api_documentation": "https://context7.com/docs",
    "use_official_api": True,
    "require_api_key": True,
    "results": "JSON",
}

categories = ["it"]
# the endpoint carries no pagination parameter -- one page per query
paging = False

base_url = "https://context7.com/api/v3/search"
api_key = ""
"""Required -- the same key serves the hosted MCP server (free tier: 1,000
calls per month)."""


def setup(_engine_settings: dict[str, t.Any]):
    if not api_key:
        raise ValueError("missing api key (create one at https://context7.com)")


def request(query: str, params: "OnlineParams"):
    args = {"query": query, "type": "json"}
    params["url"] = f"{base_url}?{urlencode(args)}"
    params["headers"]["Authorization"] = f"Bearer {api_key}"


def _trim(text: str, limit: int = 400) -> str:
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rstrip() + " …"
    return text


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()

    data = resp.json()
    # both snippet lists share one 1-based rank space -- read in rank order;
    # generationDate is the snippet's own generation time, not the source
    # page's publish date, so it stays unmapped
    snippets = [("code", item) for item in data.get("codeSnippets") or []]
    snippets.extend(("info", item) for item in data.get("infoSnippets") or [])
    snippets.sort(key=lambda pair: pair[1].get("rank") or 0)

    for kind, item in snippets:
        if kind == "code":
            url = item.get("codeId")
            if not url:
                continue
            # the example blocks carry no real line numbers -- the lines are
            # relabeled from 1 (the github_code doctrine)
            code = "\n".join((block.get("code") or "").strip() for block in item.get("codeList") or []).strip()
            language = item.get("codeLanguage") or ""
            res.add(
                res.types.Code(
                    url=url,
                    title=item.get("codeTitle") or item.get("pageTitle") or url,
                    # the description rides content: the theme's results view
                    # renders code results through the default text card (no
                    # code card yet), where content is the visible body
                    content=_trim(" ".join(part for part in (item.get("codeDescription") or "", code) if part)),
                    metadata=item.get("libraryId") or "",
                    code_language=language if is_valid_language(language) else "<guess>",
                    codelines=[(no, line) for no, line in enumerate(code.split("\n"), start=1) if line.strip()],
                )
            )
        else:
            url = item.get("pageId")
            if not url:
                continue
            res.add(
                res.types.MainResult(
                    url=url,
                    title=item.get("breadcrumb") or url,
                    content=_trim(item.get("content") or ""),
                    metadata=item.get("libraryId") or "",
                )
            )

    return res
