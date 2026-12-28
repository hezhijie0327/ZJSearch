# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the ``direct_answer`` tool -- spec and sanitizer.

The researcher's way to end a run WITHOUT research: it submits the
answer itself and the run settles with it (the write turn is skipped).
Whether a question needs research is the model's own judgment, made
with the question in hand.

The LOOP intercepts a USABLE, SOLO call (the ``ask_user`` pattern); a
call that reaches the executor (an empty answer, or one mixed into a
parallel batch) settles as an error row and the run continues.
"""

import typing as t

from searx.zjsearch.ai.core.text import raw_args

DIRECT_ANSWER_TOOL = "direct_answer"

MAX_ANSWER_CHARS = 60_000
"""The submitted answer's ceiling -- a sanity bound against a runaway
generation, far above any direct answer."""

INSTRUCTIONS = """\
Answer WITHOUT research and WITHOUT the writer, ONLY on turn 1 (BEFORE any
gathering) for pure no-lookup requests: chat/greetings,
writing/rewriting/translating supplied text, pure reasoning or creative work, or
explicit "do not search". NEVER for world facts, specs or news (those go to
search_web so the writer cites [n]), never for report/deck deliverables.

TWO WAYS THIS TOOL MISFIRES (avoid both):
1. Ending research with it: NEVER call direct_answer AFTER search_web or any
other gathering or calculation calls to "end the run" or "submit for the writer". It
SKIPS the writer and drops your gathered [n] citations and ledger facts from the
answer. To end research you emit NO tool calls at all -- just an empty tool-call
turn.
2. Writing the answer in your step note instead: prose in your narration is NEVER
delivered as the answer. If no lookup is needed, put the complete answer INSIDE the
"answer" argument of direct_answer and call direct_answer ALONE (the ONLY call of
its turn -- mixed with other calls it fails as an error row and the run continues).

"answer" renders VERBATIM to the reader: user's language, clean markdown, NO [n] or
[*] marks, opens on substance in line 1 (no preamble), sized to the ask (plain prose
for short replies, flat lists only when needed, $$...$$ math never single $, no raw
HTML or markdown images), ends on substance with no pleasantry or trailing question."""


def direct_answer_spec() -> dict[str, t.Any]:
    """The no-research exit: the model submits the run's answer itself
    and the run settles with it (the write turn is skipped)."""
    return {
        "name": DIRECT_ANSWER_TOOL,
        "description": """\
Submit a standalone no-lookup answer (chat, writing, translation) with NO
writer and NO citations, ONLY before any research has been gathered.
The text is shown to the user EXACTLY as written.  NEVER use this to end
or submit a researched run -- to finish research, end your turn with
ZERO tool calls so the writer writes from your gathered [n] sources.
MUST be the ONLY call of its turn (mixed with others it fails).""",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {
                    "type": "string",
                    "description": (
                        "The complete reader-facing answer in markdown and the user's "
                        "language -- opens directly on substance, no preamble, "
                        "no citation marks, sized to the ask."
                    ),
                },
            },
            "required": ["answer"],
        },
    }


def parse_direct_answer_call(call: dict[str, t.Any]) -> str | None:
    """The submitted answer out of a ``direct_answer`` call; ``None``
    when the call carries no usable text (the loop then lets it reach
    the executor, which settles the row as an error)."""
    answer = str(raw_args(call).get("answer") or "").strip()
    return answer[:MAX_ANSWER_CHARS] or None
