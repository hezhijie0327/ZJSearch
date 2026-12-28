# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the ``ask_user`` tool -- spec.

The mid-research human-in-the-loop escape hatch: the model may stop and
ask instead of guessing.  The wire shape mirrors
``gates.sanitize_questions`` EXACTLY (single/multi + 2-4 options; every
question carries the client's free-text line) -- a type the sanitizer
would downgrade must not be advertised.  The run ends with the
questions; the answers travel back as ``clarifications``.
"""

import typing as t

ASK_USER_TOOL = "ask_user"

INSTRUCTIONS = """\
Ask when NOT asking risks the run on a wrong guess: ambiguous subject (acronym for
unrelated products) one search won't settle; user-only scope/budget/success
criteria; high-stakes money/health/legal/purchase assumptions.  NEVER ask what one
quick search settles, broad info topics, or what the confirmed direction / live
steering already answered.
SOLO mechanical rule: ask_user parks the run awaiting answers and the loop DROPS
sibling calls in the same batch UNEXECUTED -- always call ALONE, ONCE, <=3
questions, 2-4 distinct options each in user's language (type "single", or "multi"
when multiple apply; yes/no = single ["Yes","No"]).  User has free text on every
question.  intro = one short sentence on why it matters."""


def ask_user_spec() -> dict[str, t.Any]:
    """The mid-research human-in-the-loop tool: the model may stop and ask
    instead of guessing -- when the request is genuinely ambiguous, when
    the user's success criteria are unstated, or when the answer's stakes
    make a wrong assumption expensive (forecasts, recommendations with
    money/health/legal consequences).  The run ends with the questions;
    the answers travel back as ``clarifications``.  The wire shape here
    mirrors ``gates.sanitize_questions`` EXACTLY (single/multi + 2-4
    options; every question carries the client's free-text line) -- a
    type the sanitizer would downgrade must not be advertised."""
    return {
        "name": ASK_USER_TOOL,
        "description": """\
Stop researching and ask the user for direction: the run parks awaiting
their answer and resumes once they answer.  MUST be the ONLY call of its
turn (any sibling tool calls in the same batch are dropped unexecuted).
At most 3 questions, each single/multi with 2-4 concrete options (user
always has a free-text line).""",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "intro": {"type": "string", "description": "One sentence on why you ask."},
                "questions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "q": {"type": "string", "description": "The question to the user."},
                            "type": {
                                "type": "string",
                                "enum": ["single", "multi"],
                                "description": (
                                    (
                                        "single = pick one option; multi = pick any.  The user can always add "
                                        "free text on every question -- a yes/no question is a single with "
                                        "options [\"Yes\", \"No\"]."
                                    )
                                ),
                            },
                            "options": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": (
                                    "2-4 short, concrete, mutually distinct options in the user's "
                                    "language (include a sensible balanced/default option where natural)."
                                ),
                            },
                        },
                        "required": ["q", "type"],
                    },
                    "description": "At most 3 questions.",
                },
            },
            "required": ["questions"],
        },
    }
