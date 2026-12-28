# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the ``set_deliverable`` tool -- spec and call parsing.

The output-shape flip (quality/goal): the model commits the run's
DELIVERABLE format (a written report, a presentation deck) while the
research is still running -- an outline is minted on the spot and the
write phase switches from the single-answer shape to the outline-driven
document.  The shape is a run-level contract, not a per-turn result:
this is a CONTROL tool in the paid-bang family (it flips run state and
answers with an acknowledgement, the document itself arrives at write
time).
"""

import typing as t

from searx.zjsearch.ai.core.text import raw_args

SET_DELIVERABLE_TOOL = "set_deliverable"

SHAPES = ("report", "deck")

INSTRUCTIONS = """\
Commits the final answer's deliverable FORM: default is a structured chat
answer; "report" = bound sectioned document, "deck" = chapter slide skeleton.
The writer produces the document at the write phase (one cited pass), never
this call.

WHEN: commit as soon as the request NAMES/asks for a report, briefing doc or
PPT/slides/presentation (or deliverable_hint / user steer asks).  Do NOT flip
an ordinary question merely because its topic is broad -- default to a
structured answer unless the user asked for a document.

HOW: call EARLY (round 1 IN PARALLEL with first search_web calls, never a
solo flip-only turn).  The skeleton mints and shows immediately and returns
to you so remaining rounds gather toward its sections.  Call ONCE: a second
call only re-mints and wastes tokens.  After committing KEEP RESEARCHING
normally -- every gathered source feeds sections.  Do not re-call when the
run already has a report/deck structure (reader can re-pick on the rail)."""
"""The deliverable-shape doctrine -- injected into the system prompt's
<tool_notes> whenever the tool is registered."""


def set_deliverable_spec() -> dict[str, t.Any]:
    """The output-shape flip (quality/goal): commit the run's deliverable
    format -- an outline is minted immediately and the write phase
    produces the outline-driven document; the research itself continues
    unchanged."""
    return {
        "name": SET_DELIVERABLE_TOOL,
        "description": """\
Set the DELIVERABLE SHAPE of this run's final answer: "report" (an
outline-driven document -- title, sections, dense citations) or "deck"
(the same chapter skeleton on a presentation-slide contract).  Call it
EARLY (round 1, batched with opening searches) when the request names or
asks for a report/deck -- not merely because a topic is broad.  Mints the
skeleton immediately and keeps research running; the document is
written at the write phase.  Default (no call) is a structured answer.""",
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "shape": {
                    "type": "string",
                    "enum": list(SHAPES),
                    "description": (
                        "report = a written, section-structured research document; deck ="
                        "chapter slides for a presentation."
                    ),
                },
            },
            "required": ["shape"],
        },
    }


def parse_set_deliverable_call(call: dict[str, t.Any]) -> str | None:
    """The sanitized shape out of a ``set_deliverable`` call: one of
    :data:`SHAPES`, ``None`` on anything malformed (the handler teaches
    the correct shape)."""
    args = raw_args(call)
    shape = str(args.get("shape") or "").strip().lower()
    return shape if shape in SHAPES else None
