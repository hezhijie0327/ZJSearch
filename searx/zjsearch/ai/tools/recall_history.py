# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``recall_history`` tool: one self-contained package -- the
model-facing spec, the call parser and the service it backs (the model's
RAG window into the user's research library -- the SERVER's store of
sources, reader full-texts and uploaded documents accumulated across
sessions).  The tool is offered whenever the store is configured; the
model's own query retrieves the material in-process.

A page/document match returns its content head; a source-only match
returns the identity plus the instruction to re-verify it live through
``browse`` -- past material supplements, live sources win.

THE RED LINE (AGENTS.md): this is supplementary, OPT-IN material -- the
model asks for its past when a stored page may hold the missing detail;
it never substitutes for live search and stale content loses to live
sources.  The server OWNS the store: the run projection writes it, the
recall reads it; nothing rides the request from a browser."""

import typing as t

from searx.zjsearch.ai.core.text import query_terms, raw_args

RECALL_HISTORY_TOOL = "recall_history"

INSTRUCTIONS = """\
User's prior research and past uploads.  Call recall_history DIRECTLY by name -- it
is an INLINE tool already in your tool list (never look for it in tool discovery).
- Use when the user references earlier work ("last time", "that page", an earlier
framework/upload) or a recurring topic; skip fresh one-off topics.
- Past content may be OUTDATED: it supplements, NEVER replaces, live search (keep
search_web for time-sensitive facts).  Full-text excerpts support facts with their
given [n]; source-only/title matches are identities only -- read the page with a
reader tool (if on your surface) or search fresh before relying on it.  User files
are user material, not independent proof."""

MAX_ENTRIES = 12
"""Index entries per request -- pages carry a ~1500-char text head."""
MAX_TEXT = 1500
"""Per-entry text head at parse time (the store query truncates)."""
MATCH_LIMIT = 4
"""Matches returned per tool call, each with its content slice."""


def recall_history_spec() -> dict[str, t.Any]:
    """The ``recall_history`` tool spec -- registered whenever the server
    store is configured."""
    return {
        "name": RECALL_HISTORY_TOOL,
        "description": """\
Call THIS tool directly (it is one of your inline instruments, never an
mcp-discovered one) to search the user's research library -- the ZJSearch
knowledge base on this server: pages earlier runs read in full, sources
past runs already touched, and files the user uploaded (frameworks,
reports, data).  Full-text matches return their content head as numbered
[n] sources you can cite; source-only matches return their identity;
uploaded files arrive as named context blocks.  Call it EARLY when the
question references past work, uploads, or a recurring topic.""",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Keywords for the past page's topic"
                        ' (e.g. "shinkansen ticket prices", "camera sensor review").'
                    ),
                },
            },
            "required": ["query"],
        },
    }


def parse_query(call: dict[str, t.Any]) -> str:
    """The tool call's query -- sanitized."""
    args = raw_args(call)
    return str(args.get("query") or "").strip()[:200]


def parse_entries(raw: t.Any) -> list[dict[str, str]]:
    """The run payload's ``recall_history`` index -- sanitized.  An entry
    with a ``text`` head is a reader page; one without is a corpus source
    (identity only).  An entry WITHOUT a url is a USER-UPLOADED FILE (the
    knowledge base's attachment documents): locally archived material no
    reader can re-fetch -- its text head is the whole point."""
    out: list[dict[str, str]] = []
    if isinstance(raw, list):
        for item in raw[:MAX_ENTRIES]:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if url:
                out.append(
                    {
                        "url": url[:500],
                        "title": str(item.get("title") or "")[:300],
                        "host": str(item.get("host") or "")[:120],
                        "text": str(item.get("text") or "")[:MAX_TEXT],
                    }
                )
            elif item.get("title") and item.get("text"):
                out.append(
                    {
                        "url": "",
                        "title": str(item.get("title"))[:300],
                        "host": "",
                        "text": str(item.get("text"))[:MAX_TEXT],
                    }
                )
    return out


def rank(entries: list[dict[str, str]], query: str, limit: int = MATCH_LIMIT) -> list[dict[str, str]]:
    """Keyword-score the index (terms against title + text head); entries
    matching the TITLE rank above text-only matches.  Simple, fast,
    deterministic -- the index is tiny and the semantic half already ran
    client-side when the index was picked."""
    terms = query_terms(query)
    if not terms:
        return []
    scored: list[tuple[float, dict[str, str]]] = []
    for entry in entries:
        title = entry["title"].lower()
        text = entry["text"].lower()
        score = 0.0
        for term in terms:
            if term in title:
                score += 2.0
            elif term in text:
                score += 1.0
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=lambda pair: -pair[0])
    return [entry for _, entry in scored[:limit]]
