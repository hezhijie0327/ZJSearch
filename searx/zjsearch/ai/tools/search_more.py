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
        "description": (
            "Pull the NEXT batch of results for a search you already ran"
            " -- a promising SERP's hits past the feed window (the first"
            " search feeds only the head).  query must be the EXACT text"
            " of that earlier search_web call; count caps the pull"
            " (default 10, max 20).  Results join your sources with fresh"
            " [n] numbers -- citable like any search hit."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The EXACT query text of the earlier search_web call",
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
- search_more(query, count): the rest of a search you ALREADY ran.  A
  SERP whose head looks promising but thin -- pull deeper instead of
  re-searching with mutated keywords.  query is the EXACT text of that
  earlier search_web call (the archive holds the recent ones); every
  hit comes back with a fresh [n], citable and already in your source
  registry.  Unknown queries and exhausted lists answer honestly --
  they are not errors, move on."""
