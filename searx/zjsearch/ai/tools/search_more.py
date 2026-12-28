# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``search_more`` tool: pull the NEXT batch of an ALREADY-RUN search.

The search feed window is deliberately small (5 deep + 5 shallow) --
everything past it rides the settlement as display-only ``more_results``
the model can never read.  When a SERP looks promising and the model
wants deeper, it used to have to re-search with mutated keywords (the
duplicate guard refusing the verbatim repeat) -- an instrument the task
never asked for.  This tool is the direct lane: the archive keeps the
FULL ranked list of the recent searches and the tool mints fresh [n]s
for the next unfed hits (registry, corpus, coverage -- exactly the
lanes a search's own results join).
"""

from __future__ import annotations

import typing as t

from searx.zjsearch.ai.core.text import raw_args

SEARCH_MORE_TOOL = "search_more"

ARCHIVE_CAP = 8
"""The recent-search archive's size (full ranked lists are cheap, the
keys are the model's own query texts)."""

MORE_DEFAULT = 10
MORE_MAX = 20


def search_more_spec() -> dict[str, t.Any]:
    """The tool spec: the query must be the EXACT text of a previous
    ``search_web`` call (the archive's key); ``count`` bounds the pull."""
    return {
        "name": SEARCH_MORE_TOOL,
        "description": """\
Pull the NEXT unfed hits of a search_web query you ALREADY ran (the
archive holds the last 8 distinct query texts).  Use it when a SERP's
head (top 10 shown earlier) looks promising but thin, instead of
re-searching with mutated keywords.  query must be the EXACT text of
that earlier search_web call; count caps the pull (default 10, max 20).
Already-fed urls are skipped; fresh hits join the source registry with
new citable [n] numbers and snippets.  Runs alongside search_web calls
in the same parallel batch.  An unknown query or an exhausted list
answers honestly -- move on to a fresh angle rather than retrying.""",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "The EXACT query string of an earlier search_web call this run (the "
                        "archive key, not a new query)."
                    ),
                },
                "count": {
                    "type": "integer",
                    "description": "How many more results to pull (1-20, default 10)",
                },
            },
            "required": ["query"],
        },
    }


def parse_call(call: dict[str, t.Any]) -> tuple[str, int]:
    """The tool call's ``(query, count)`` -- sanitized."""
    args = raw_args(call)
    query = str(args.get("query") or "").strip()[:200]
    try:
        count = int(args.get("count") or MORE_DEFAULT)
    except (TypeError, ValueError):
        count = MORE_DEFAULT
    return query, max(1, min(count, MORE_MAX))


INSTRUCTIONS = """\
The NEXT unfed hits of a search_web query you ALREADY ran (archive keeps the last 8
distinct queries): fresh [n] numbers, snippets and source cards for hits below the
feed window.
- query = EXACT earlier search_web query text (never a new query); optional count
default 10, max 20.  Already-fed URLs are skipped.
- Use when a SERP's head looks promising but thin -- instead of mutating keywords.
Batch in parallel with new search_web calls on other facets, never as a solo round.
- Unknown or fully-fed queries answer with a plain notice, not an error -- move to a
fresh angle."""
