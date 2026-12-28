# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The ``message_subtask`` tool: the FOLLOW-UP channel to an
already-delegated subagent.

The digest's ``[Subtask Sn]`` tag is the subagent's stable handle: the
lead's ``message_subtask(id, message)`` resumes THAT subagent -- its
conversation (sources, ledger, reads) is kept verbatim -- with a
correction, a new angle or a gap-closing instruction, and a fresh
digest comes back.  Re-delegation would re-search the facet from zero;
the follow-up spends turns, not a new context."""

import typing as t

from searx.zjsearch.ai.core.text import raw_args

MESSAGE_SUBTASK_TOOL = "message_subtask"

INSTRUCTIONS = """\
Resume an ALREADY-delegated child inside its kept context (sources, ledger, reads)
instead of re-delegating.
- WHEN: a close-but-incomplete digest, a reported gap to close now, or a
correction/new angle on the SAME subtask. New independent facet ->
delegate_research.
- id: ONLY the handle ("S1", "S2") from [Subtask Sn], NOT "[Subtask S1]" or the
title.
- MAX 4 follow-ups per child per run (5th refused): pack ALL corrections and needed
changes into ONE complete message (up to 2000 chars), never drip-feed.
- If the child runs in a background lane, the message queues and chains on settle --
never resend it."""

FOLLOWUP_MAX = 4
"""Follow-up messages one subagent may receive per run -- the resume
channel's spend cap (each resume re-runs up to the subagent's round
budget on its own)."""


def message_subtask_spec() -> dict[str, t.Any]:
    """The follow-up tool's spec: a message to an ALREADY-delegated
    subagent, resumed inside the context it built."""
    return {
        "name": MESSAGE_SUBTASK_TOOL,
        "description": """\
Send a FOLLOW-UP to a subagent you already delegated to (its digest's
[Subtask Sn] tag is the id): it resumes with its full research context
still in place -- the sources it numbered, its findings ledger, the
pages it read -- works your message and reports a FRESH digest.""",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": (
                        "The subagent's short handle from its digest tag: just \"S1\", \"S2\", "
                        "etc. (not brackets or title)."
                    ),
                },
                "message": {
                    "type": "string",
                    "description": "Complete follow-up instruction (up to 2000 chars): what to"
                    " keep, the correction/missing piece/new angle, and the"
                    " digest details needed back -- self-contained, packed in one.",
                },
            },
            "required": ["id", "message"],
        },
    }


def parse_message_subtask_call(call: dict[str, t.Any]) -> dict[str, str]:
    """The sanitized follow-up out of a ``message_subtask`` call."""
    args = raw_args(call)
    return {
        "id": str(args.get("id") or "").strip().upper()[:16],
        "message": str(args.get("message") or "").strip()[:2000],
    }
