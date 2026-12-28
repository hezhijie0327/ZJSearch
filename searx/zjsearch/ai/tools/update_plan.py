# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the ``update_plan`` tool -- spec and call parsing.

The living task list (quality/goal): the model decomposes the request
into subtasks, keeps their statuses current AND reshapes the plan as the
evidence demands -- the client renders the list as the task card, and
the coverage tracker only records PROVENANCE (which source titles
landed on which subtask); statuses are never written here.
"""

import typing as t

from searx.zjsearch.ai.core.text import raw_args

UPDATE_PLAN_TOOL = "update_plan"

INSTRUCTIONS = """\
Task card AND ledger checked by the loop at stop.
- FULL-LIST REPLACE every call (resend all surviving items; newest list replaces
card).  status ONLY "pending" / "active" / "done" (any other word resets to
"pending"); DROP an item by OMITTING it.
- Never a solo turn: open in round 1 IN PARALLEL with first search_web wave, update
alongside later gathering calls.
- Statuses are yours to set (system only counts sources): "done" as soon as evidence
is gathered, never mark un-researched work done.
- Surprises (new player, contradicting number, broken assumption) are plan EDITS via
full list.
- Subtasks left not done trigger loop continuation nudges -- close or omit them
honestly before stopping."""
"""The living-plan doctrine -- injected into the system prompt's
<tool_notes> whenever the tool is registered."""


def update_plan_spec() -> dict[str, t.Any]:
    """The living task list (quality/goal): the model decomposes the
    request into subtasks and keeps the plan current -- the client
    renders the list as the task card, and the list drives what gets
    delegated next."""
    return {
        "name": UPDATE_PLAN_TOOL,
        "description": """\
Write the complete research SUBTASK LIST (the ONLY way plan items and
their statuses change; full-list REPLACE, never a diff).  Items:
title + status in pending / active / done.  Batch it alongside the
round's search / read calls -- never spend a turn on it alone.
Subtasks not marked done (or omitted) keep the ledger open.""",
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {
                                "type": "string",
                                "description": "The subtask, one concrete research question/topic.",
                            },
                            "status": {
                                "type": "string",
                                "enum": ["pending", "active", "done"],
                                "description": (
                                    "pending = not started; active = being researched this round; done ="
                                    "evidence gathered (use done to close a finished subtask)."
                                ),
                            },
                        },
                        "required": ["title", "status"],
                    },
                    "description": (
                        (
                            "The COMPLETE list, sized to the question (a handful for a simple "
                            "one, more when the facets demand it) -- not a diff; the newest call "
                            "REPLACES the card."
                        )
                    ),
                },
            },
            "required": ["items"],
        },
    }


def parse_plan_call(call: dict[str, t.Any]) -> list[dict[str, str]]:
    """The sanitized task list out of a ``update_plan`` call.  No item cap:
    the plan is the model's -- it sizes the list to the question (the
    title/status caps are the only sanitation)."""
    args = raw_args(call)
    items = args.get("items")
    out: list[dict[str, str]] = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()[:200]
        status = str(item.get("status") or "pending").strip().lower()
        if not title:
            continue
        out.append({"title": title, "status": status if status in ("pending", "active", "done") else "pending"})
    return out
