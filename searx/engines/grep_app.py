# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""grep.app -- literal-pattern code search across a million public GitHub
repositories (`grep.app`_), the same index the site's search box and the
hosted ``searchGitHub`` MCP tool serve.

.. _grep.app: https://grep.app

The engine reads the site's keyless JSON API (``GET /api/search``): every
hit carries the repository, branch, file path and a syntax-highlighted
table of the matching lines.  Each hit becomes a `Code` result -- a link
to the file on GitHub (the ``blob`` permalink, anchored at the snippet's
first line), the matched lines as ``codelines`` with their real line
numbers, the ``<mark>``-wrapped rows as ``hl_lines`` -- with the fragment
riding ``content`` as well, so the theme's text-card rendering shows the
code today.  The API rate-limits anonymous callers aggressively -- a 429
rides searxng's normal suspension ladder -- so the engine answers ONE page
per query.

.. code:: yaml

  - name: grepapp
    engine: grep_app
    shortcut: grep
    disabled: false

The API has no pagination parameter and no date filter -- one page per
query.
"""

import typing as t
from urllib.parse import urlencode

from lxml import html as lxml_html

from searx.result_types import EngineResults

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Response
    from searx.search.processors import OnlineParams

about = {
    "website": "https://grep.app",
    "wikidata_id": None,
    "official_api_documentation": "https://grep.app",
    "use_official_api": True,
    "require_api_key": False,
    "results": "JSON",
}

categories = ["it"]
# the API carries no pagination parameter -- one page per query
paging = False

base_url = "https://grep.app/api/search"


def request(query: str, params: "OnlineParams"):
    args = {"q": query}
    params["url"] = f"{base_url}?{urlencode(args)}"


def _trim(text: str, limit: int = 400) -> str:
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rstrip() + " …"
    return text


def _snippet(markup: str) -> tuple[list[tuple[int, str]], set[int], int]:
    """The highlighted-snippet table as ``(codelines, hl_lines, first_line)``.

    Every row carries its real ``data-line`` number (the numbering can be
    disjoint -- separate matching regions of one file), and the rows the
    service wrapped in ``<mark>`` become the highlighted lines.  The first
    line number is the GitHub anchor (``0`` when the table carries none).
    """
    if not markup:
        return [], set(), 0
    root = lxml_html.fromstring(markup)
    codelines: list[tuple[int, str]] = []
    hl_lines: set[int] = set()
    first = 0
    for row in root.xpath("//tr[@data-line]"):
        try:
            line_no = int(row.get("data-line") or 0)
        except ValueError:
            continue
        if not line_no:
            continue
        if not first:
            first = line_no
        if row.xpath(".//mark"):
            hl_lines.add(line_no)
        text = (row.xpath("string(.//pre)") or "").strip()
        if text:
            codelines.append((line_no, text))
    return codelines, hl_lines, first


def response(resp: "SXNG_Response") -> EngineResults:
    res = EngineResults()

    for hit in resp.json().get("hits", {}).get("hits") or []:
        repo = hit.get("repo") or ""
        path = hit.get("path") or ""
        if not repo or not path:
            continue
        codelines, hl_lines, first_line = _snippet((hit.get("content") or {}).get("snippet") or "")
        url = f"https://github.com/{repo}/blob/{hit.get('branch') or 'HEAD'}/{path}"
        if first_line:
            url += f"#L{first_line}"
        res.add(
            res.types.Code(
                url=url,
                # the github_code title shape: repository dot basename (the
                # full path rides the filename field and the RSS payload)
                title=f"{repo} · {path.rsplit('/', 1)[-1]}",
                filename=path,
                # the matched fragment rides content as well: the theme's
                # results view renders code results through the default text
                # card (no code card yet), where content is the visible body
                content=_trim("\n".join(line for _, line in codelines)),
                repository=f"https://github.com/{repo}",
                codelines=codelines,
                hl_lines=hl_lines,
            )
        )

    return res
