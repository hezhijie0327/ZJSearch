# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``delegate_research`` tool: one subagent per delegation -- a
nested research loop with its OWN context window.

The delegation contract is the four-field shape Anthropic's multi-agent
lessons converged on (objective / output format / tool guidance /
boundaries): without it subagents duplicate work or miss the point; the
parent registry is SHARED so an overlapping search settles as
``duplicate`` mechanically.  The subagent reports a COMPRESSED digest
(facts + gaps + the source lines) -- the compression is the point: the
lead keeps the conclusions, the child's raw reads never reach it.

The digest's ``[Subtask Sn]`` tag is the subagent's stable handle: the
lead's ``message_subtask(id, message)`` resumes THAT subagent -- its
conversation (sources, ledger, reads) is kept verbatim -- with a
correction, a new angle or a gap-closing instruction, and a fresh
digest comes back.  Re-delegation would re-search the facet from zero;
the follow-up spends turns, not a new context."""

import typing as t

from searx.zjsearch.ai.core.text import raw_args

DELEGATE_RESEARCH_TOOL = "delegate_research"

INSTRUCTIONS = """\
Delegate INDEPENDENT heavy facets or wide reading sweeps whose raw pages would
flood your context -- NEVER a quick lookup you can answer with parallel search.
Deep Search: prefer your own parallel waves, delegate only heavy independent
sub-investigations.  Deep Research: core parallel instrument.

FOUR-FIELD BRIEFS prevent duplicate work: objective (exact question, named
entities/constraints), output_format (digest shape needed), tool_guidance
(where to look / skip), boundaries (what other subtasks own -- out of scope).
Batch 3-4 independent delegations in ONE round while you research YOUR facets
in the same turn.

RESULTS and HANDLES: each child's active facts promote into your record_findings
ledger automatically; digests arrive as tool results OR, for background-
promoted tasks, later as <task_result subagent="Sn"> messages at round
boundaries.  Synthesize across digests -- never re-search what they settled
or re-copy all their facts verbatim.  Digest tag [Subtask Sn] gives permanent
handle Sn: follow up on THAT child via message_subtask(id="Sn", ...) for
corrections or close-but-incomplete digests (max 4 follow-ups per child, so
pack a complete message) -- never spawn a fresh child to redo the same facet."""
"""The delegation doctrine -- injected into the system prompt's
<tool_notes> whenever the delegation tools are registered (Deep Search
and Deep Research)."""


def delegate_research_spec() -> dict[str, t.Any]:
    """The delegation tool's spec: the four-field contract plus the
    title the timeline row carries."""
    return {
        "name": DELEGATE_RESEARCH_TOOL,
        "description": """\
Delegate ONE independent research subtask to a subagent -- a nested
researcher with its own context window that searches and reads pages,
then reports a compressed digest back to you.  One call = one subagent;
batch independent subtasks in one round to run them in parallel.  Brief
it like a colleague: objective (what to establish), output_format (what
the digest must contain), tool_guidance (where to look, what to skip),
boundaries (what is OUT of scope).""",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "A 4-12 word label for the timeline (the subtask's name).",
                },
                "objective": {
                    "type": "string",
                    "description": "What the subagent must establish -- specific, self-contained,"
                    " with the key entities/numbers/constraints named.",
                },
                "output_format": {
                    "type": "string",
                    "description": "What the digest back to you must contain (facts with numbers/dates,"
                    " a comparison table, a ranked list...).",
                },
                "tool_guidance": {
                    "type": "string",
                    "description": "Where to look: query languages, source types to prefer, pages worth"
                    " reading in full.",
                },
                "boundaries": {
                    "type": "string",
                    "description": "What is OUT of scope (other subtasks own it; do not research it here).",
                },
            },
            "required": ["title", "objective", "output_format", "tool_guidance", "boundaries"],
        },
    }


def parse_delegate_research_call(call: dict[str, t.Any]) -> dict[str, str]:
    """The sanitized delegation out of a ``delegate_research`` call."""
    args = raw_args(call)
    parsed: dict[str, str] = {}
    for field in ("title", "objective", "output_format", "tool_guidance", "boundaries"):
        parsed[field] = str(args.get(field) or "").strip()[:600]
    if not parsed["title"]:
        parsed["title"] = parsed["objective"][:60]
    return parsed
