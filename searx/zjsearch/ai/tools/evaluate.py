# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the ``evaluate`` tool (the decision model) -- spec, call parsing, row.

The decision-model delegation tool: ONE forward pass answers
NAMED judgment questions about a state -- the tie-breaker for torn
calls (which of two sources is more authoritative, does this snippet
satisfy the subtask, is the claim supported), with a probability
distribution per answer instead of a guess.  It judges ONLY the state
handed to it (it cannot search and knows no facts) and never carries
facts the sources must cite; the model-facing forward pass itself lives
in :py:mod:`searx.zjsearch.ai.llm.decision`.
"""

import typing as t

from searx.zjsearch.ai.core.text import raw_args
from searx.zjsearch.ai.llm import decision

EVALUATE_TOOL = "evaluate"

MAX_REFS = 6
"""Gathered sources one call may name by [n] -- the by-reference lane."""

STATE_CHARS = 6000
"""The judged state's budget: the model's own words plus the attached
sources' text together stay under it (the forward pass reads a compact
state)."""

INSTRUCTIONS = """\
Reach for it when YOU are torn or a call is borderline -- which of two
sources better matches the subtask, whether a snippet is really about X,
whether the evidence supports a claim, a tie-break between candidates --
and to VERIFY what the answer will lean on before the research ends:
that a load-bearing figure rests on what its source actually says, that
a source is about the product and not its competitor.  It judges ONLY
the state you hand it -- it cannot search and knows no facts: never use
it to find information, and cite sources for facts regardless of its
verdict.  Hand it COMPACT state (a few hundred words at most): a title
plus snippet, the two options side by side, the claim plus the passage
that supports it -- or name gathered sources BY NUMBER (sources: [3, 7])
and their archived text is attached for you, so you paste no evidence.
An unverified load-bearing claim is a guess you published."""


def evaluate_spec() -> dict[str, t.Any]:
    """The decision-model delegation tool: ONE forward pass
    answers NAMED judgment questions about a state -- the tie-breaker for
    torn calls (which of two sources is more authoritative, does this
    snippet satisfy the subtask, is the claim supported), with a
    probability distribution per answer instead of a guess.  It is NOT a
    search substitute (it knows nothing beyond the state handed to it)
    and never carries facts the sources must cite.  The question
    vocabulary is the wire's own: ``choice`` (criteria = option name ->
    description, add an ``other`` fallback), ``score`` (criteria = an
    ordered legend array, 3-7 levels), ``noul`` (criteria optionally
    {"true": ..., "false": ...})."""
    return {
        "name": EVALUATE_TOOL,
        "description": """\
Delegate ONE structured judgment to a fast decision model (no text
generation, one forward pass): pick between candidates (choice), grade
something on an ordered scale (score), or answer a yes/no question
about the material (noul) -- each with probabilities.  Name gathered
sources by number and their archived text is attached to the judgment.""",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "string",
                    "description": "The material to judge (optional when sources are named), COMPACT (a few hundred words at most): a source's title + snippet, the two candidate options side by side, the claim plus the passage that supports it.",
                },
                "images": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Optional image URLs from the gathered material for a"
                        " VISUAL judgment (a result's thumbnail, a picture the"
                        " question is about) -- http/https or data URLs, max"
                        " 4.  Each is fetched server-side and attached as"
                        " image-1..image-N in the order given; reference them"
                        " in the state or instructions by those plain names"
                        ' ("does image-1 show visible damage?").'
                    ),
                },
                "sources": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": (
                        "Gathered sources BY NUMBER (max 6): their archived text is"
                        " attached to the state for you -- check a claim against what a"
                        " source actually says without pasting it."
                    ),
                },
                "questions": {
                    "type": "array",
                    "description": "1-4 named judgment questions.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": 'Short id for the answer, e.g. "more_authoritative".',
                            },
                            "type": {
                                "type": "string",
                                "enum": ["choice", "score", "noul"],
                                "description": "choice = pick among the criteria's named options; score = a 0-N grade against the criteria's ordered legend; noul = a yes/no (1 or 0) judgment.",
                            },
                            "instructions": {
                                "type": "string",
                                "description": "What to judge and by what standard.",
                            },
                            "criteria": {
                                "description": (
                                    "choice: option name -> short description"
                                    ' (include an "other" fallback); score:'
                                    " ordered legend array, 3-7 levels from"
                                    " low to high; noul: optional"
                                    ' {"true": ..., "false": ...}.'
                                )
                            },
                            "images": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": (
                                    "Optional image URLs judged by THIS question"
                                    " alone (a per-question candidate the shared"
                                    " images compare against) -- http/https or"
                                    " data URLs, max 4.  Refs continue the"
                                    " global numbering: the shared list rides"
                                    " image-1..N, this question's own pictures"
                                    " continue at image-N+1."
                                ),
                            },
                        },
                        "required": ["name", "type"],
                    },
                },
            },
            "required": ["questions"],
        },
    }


def _as_n(value: t.Any) -> int:
    """A source number out of the model's raw [n] token (an int, a float
    or a digit string); 0 when unusable."""
    try:
        return max(0, int(float(str(value).strip())))
    except (TypeError, ValueError):
        return 0


def attach_sources(
    state: str,
    refs: list[int],
    texts_for: t.Callable[[int], list[dict[str, t.Any]]],
) -> tuple[str, list[int]]:
    """THE BY-REFERENCE LANE: the gathered sources a call names by [n]
    join the judged state as numbered excerpts (title, url and the
    archived text -- the run's corpus holds every gathered source), so
    the model pastes no evidence.  Returns ``(state, attached)``: an
    unknown number is skipped, and the whole state -- the model's own
    words plus the excerpts -- stays within :data:`STATE_CHARS` (the
    model's words keep at most 1500 when sources ride along)."""
    if not refs:
        return state[:STATE_CHARS], []
    blocks: list[str] = []
    attached: list[int] = []
    head = state[:1500]
    share = max(400, (STATE_CHARS - len(head) - 48) // len(refs))
    for n in refs:
        chunks = texts_for(n)
        if not chunks:
            continue
        first = chunks[0]
        text = "\n".join(str(chunk.get("text") or "") for chunk in chunks)[:share]
        blocks.append(
            f"[{n}] {str(first.get('title') or '').strip()}\n{str(first.get('url') or '').strip()}\n{text}".strip()
        )
        attached.append(n)
    if not blocks:
        return state[:STATE_CHARS], []
    return (f"{head}\n\n" if head else "") + "Sources:\n\n" + "\n\n".join(blocks), attached


def parse_evaluate_call(
    call: dict[str, t.Any],
) -> tuple[str, dict[str, dict[str, t.Any]], list[str], list[int]] | None:
    """``(state, wire questions, image urls, source numbers)`` off the raw
    call arguments, or ``None`` when unusable: the questions arrive as
    the spec's array OR as the wire's named-question dict (models echo
    both shapes -- both normalize), types are whitelisted, the state and
    question caps keep the forward pass fast (images cap at the service's
    own ceiling).  ``sources`` names gathered sources by [n] -- the
    by-reference lane (:py:func:`attach_sources`); a state is optional
    when sources are named."""
    try:
        args = raw_args(call)
    except Exception:  # pylint: disable=broad-except
        return None
    state = str(args.get("state") or "").strip()
    raw_refs = args.get("sources")
    refs = [_as_n(item) for item in raw_refs][:MAX_REFS] if isinstance(raw_refs, (list, tuple)) else []
    refs = [n for n in refs if n > 0]
    raw_questions = args.get("questions")
    if isinstance(raw_questions, dict):
        raw_questions = [{**(q if isinstance(q, dict) else {}), "name": name} for name, q in raw_questions.items()]
    if (not state and not refs) or not isinstance(raw_questions, list):
        return None
    raw_images = args.get("images")
    images = (
        [str(url).strip() for url in raw_images if str(url or "").strip()][: decision.MAX_IMAGES]
        if isinstance(raw_images, (list, tuple))
        else []
    )
    questions: dict[str, dict[str, t.Any]] = {}
    for raw in raw_questions[:4]:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name") or "").strip()[:64]
        qtype = str(raw.get("type") or "").strip()
        if not name or qtype not in ("choice", "score", "noul"):
            continue
        question: dict[str, t.Any] = {"type": qtype}
        instructions = str(raw.get("instructions") or "").strip()[:400]
        if instructions:
            question["instructions"] = instructions
        # the per-question pictures (the raw URLs -- the service resolves
        # them into the request's asset pool and re-stamps each question
        # with the resolved refs)
        raw_images = raw.get("images")
        if isinstance(raw_images, (list, tuple)) and raw_images:
            question["images"] = [str(url or "").strip() for url in raw_images if str(url or "").strip()][
                : decision.MAX_IMAGES
            ]
        criteria = raw.get("criteria")
        if isinstance(criteria, (dict, list)) and criteria:
            # score criteria must be the ordered legend ARRAY (the vendor's
            # positional scoring: a dict legend cannot carry the level
            # values -- the gateway 400s and the model retries the same
            # dead shape); an unusable score question drops into the parse
            # error whose feed teaches the shapes
            if qtype == "score" and not isinstance(criteria, list):
                continue
            question["criteria"] = criteria
        questions[name] = question
    if not questions:
        return None
    return state[:STATE_CHARS], questions, images, refs


def decision_row(idx: int, call: dict[str, t.Any]) -> dict[str, t.Any]:
    """The ``evaluate`` timeline row: the label is the judgment STANDARD
    (the questions' instructions -- model-written, usually the user's own
    language), never the raw question ids ("most_worth_first_choice");
    the raw table rides the debug pane."""
    try:
        decision_args = raw_args(call)
    except Exception:  # pylint: disable=broad-except
        decision_args = {}
    raw_questions = decision_args.get("questions")
    instructions, names = [], []
    if isinstance(raw_questions, list):
        for question in raw_questions:
            if not isinstance(question, dict):
                continue
            if str(question.get("name") or ""):
                names.append(str(question["name"]))
            if str(question.get("instructions") or "").strip():
                instructions.append(str(question["instructions"]).strip())
    return {
        "id": idx,
        "tool": EVALUATE_TOOL,
        "q": (" / ".join(instructions) or " / ".join(names))[:120],
        "args": decision_args,
    }
