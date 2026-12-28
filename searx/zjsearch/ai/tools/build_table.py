# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``build_table`` tool: the report mode's structured-extraction
surface.  While reading, the researcher solidifies scattered figures
into ONE table artifact -- columns, rows, and the per-row ``refs`` (the
registry [n]s) -- instead of leaving the numbers in prose for the
writer to reassemble from memory.  The artifact rides the wire to the
client (a real table with per-row citation chips) and is appended to
the run's source feed so it enters the writer's ``<context>`` as
VERIFIED material: the writer cites and explains the table, it never
rebuilds one from memory.  ``refs`` are validated against the run's
registry -- a number the researcher has not minted is rejected, same
trust model as the gallery whitelist."""

import typing as t

from searx.zjsearch.ai.core.text import raw_args

BUILD_TABLE_TOOL = "build_table"

INSTRUCTIONS = """\
Records ONE matrix artifact card on the run's TIMELINE (2-8 essential columns, at
most 30 short-cell rows, per-row refs of gathered [n]).  Use SPARINGLY on
outline/report runs only; ordinary comparisons belong in the writer's markdown
table.
Handoff: the full table with its per-row [n] citations enters the writer's
<context> automatically AND renders as a card for the reader.  Put the [n]s of
every row in refs (they are validated against the gathered registry; unminted
numbers are dropped) so the writer can cite and explain the matrix.  Use
record_findings for cross-row verdicts, not for copying the whole matrix.
Can batch in parallel with gathering calls."""

MAX_COLUMNS = 8
"""A report table wider than this does not render; the spec steers to
the essential columns instead."""
MAX_ROWS = 30
MAX_CELL = 160
"""Per-cell cap -- a cell is a figure or a short phrase, never prose."""


def build_table_spec() -> dict[str, t.Any]:
    """The ``build_table`` tool spec."""
    return {
        "name": BUILD_TABLE_TOOL,
        "description": """\
Record ONE structured comparison matrix as a table artifact card on the
run's timeline (columns, rows of concise values, per-row [n] refs from
sources already gathered).  The table and its citations are passed into
the writer's context and shown to the reader.  Use sparingly on
report/outline runs.""",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "The table's caption, specific (e.g. Context length of frontier models).",
                },
                "columns": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "The column headers, 2-8 of them, first column the row identity.",
                },
                "rows": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "cells": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "The row's values, same order as columns.",
                            },
                            "refs": {
                                "type": "array",
                                "items": {"type": "number"},
                                "description": "The [n] source numbers backing this row.",
                            },
                        },
                        "required": ["cells"],
                    },
                    "description": "The table's rows, most important first.",
                },
                "note": {
                    "type": "string",
                    "description": "Optional one-line reading note (units, window, caveat).",
                },
            },
            "required": ["title", "columns", "rows"],
        },
    }


def parse_build_table_call(call: dict[str, t.Any]) -> dict[str, t.Any] | None:
    """One ``build_table`` call -> the sanitized artifact dict, or
    ``None`` when the call is unusable (title/columns/rows missing)."""
    args = raw_args(call)
    title = str(args.get("title") or "").strip()[:120]
    columns_raw = args.get("columns")
    rows_raw = args.get("rows")
    if not title or not isinstance(columns_raw, list) or not isinstance(rows_raw, list):
        return None
    columns = [str(col or "").strip()[:40] for col in columns_raw if str(col or "").strip()][:MAX_COLUMNS]
    if len(columns) < 2:
        return None
    rows: list[dict[str, t.Any]] = []
    for row_raw in rows_raw[:MAX_ROWS]:
        if not isinstance(row_raw, dict):
            continue
        cells = [str(cell or "").strip()[:MAX_CELL] for cell in (row_raw.get("cells") or [])[:MAX_COLUMNS]]
        if not cells:
            continue
        refs_raw = row_raw.get("refs")
        refs = (
            [int(ref) for ref in refs_raw if isinstance(ref, (int, float)) and int(ref) > 0][:8]
            if isinstance(refs_raw, list)
            else []
        )
        rows.append({"cells": cells, "refs": refs})
    if not rows:
        return None
    return {
        "title": title,
        "columns": columns,
        "rows": rows,
        "note": str(args.get("note") or "").strip()[:200],
    }
