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
Your way to answer WITHOUT research.  When the question needs no
gathering -- a greeting or conversation, a writing or rewriting task, a
translation, a definition or a fact you already know with confidence --
submit the finished answer through direct_answer instead of searching
for the sake of searching.  The submitted text IS the run's answer,
shown to the user exactly as written: answer in the question's
language, in markdown, self-contained, without citation marks (there is
nothing to cite).  Call it ALONE, as the only call of its turn, and
only when you are sure no lookup would change the answer: the moment a
fresh fact, a number you do not know or a second opinion would matter,
research first and let the write turn write.  Never use it to dodge a
question that needs evidence, and never for a deliverable request (a
report or a deck) -- those are research runs."""


def direct_answer_spec() -> dict[str, t.Any]:
    """The no-research exit: the model submits the run's answer itself
    and the run settles with it (the write turn is skipped)."""
    return {
        "name": DIRECT_ANSWER_TOOL,
        "description": """\
Submit the final answer now and end the run without research -- for a
question that needs no gathering (a greeting, a writing or rewriting
task, a translation, a fact you know).  The submitted text is shown to
the user as the run's answer.  Call it ALONE, as the only call of its
turn, and research first whenever a lookup could change the answer.""",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {
                    "type": "string",
                    "description": "The complete answer, in markdown, in the question's language.",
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
