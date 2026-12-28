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
One fast forward pass on a decision model: NO text generation, 1-4 named
questions answered TOGETHER in ONE call with probabilities.  For JUDGMENT on
material already in hand, NEVER fact discovery (it cannot search).

Pack checks into ONE call; types and criteria:
- "noul" (yes/no probability; criteria omitted): single-source claim check
  ("does [7]'s text state claim X?") or deal-breaker checks.
- "choice" (criteria REQUIRED object mapping option->short description, >=2
  options plus "other" fallback): A-vs-B picks between named candidates.
- "score" (criteria REQUIRED ordered ARRAY of 3-7 labels, low to high): grading.
Each question needs a unique short snake_case "name" and concrete "instructions".

BY REFERENCE: pass sources:[n] (max 6 numbers from EARLIER gathered rounds --
archived text is attached automatically; sources fetched in this same batch
have NO text for it yet).  Then state can be omitted or a one-line focus.
Visual checks: images:[url,...] (max 4 gathered/user image URLs) referenced
by name image-1, image-2, ... in that order inside instructions.

ALWAYS PARALLEL, NEVER SOLO: it yields no new sources and its verdict summary
reaches the writer automatically.  Fire IN PARALLEL with the next round's
search/read calls (judging past sources while gathering new ones).  Verdicts
are advisory: facts cite [n] sources, never an evaluate score, and low
confidence calls for cross-checking or hedging rather than overclaiming."""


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
Get 1-4 structured judgments from a fast decision model in ONE forward
pass (no text generation): noul = yes/no probability, choice = pick one
of the criteria's named options, score = grade on an ordered scale --
each with probabilities.  Name ALREADY-gathered sources by number
(sources: [3, 7], max 6 -- from EARLIER rounds) and their text is
attached automatically.  Run IN PARALLEL alongside this round's
parallel search / read calls on past sources, never as a solo round.""",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "string",
                    "description": (
                        "Optional focus note or COMPACT material to judge (a few hundred words"
                        " at most; not needed when sources covers it): the two options"
                        " side by side, or the claim to check."
                    ),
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
                        "Gathered sources BY NUMBER (max 6, e.g. [3, 7]): their archived"
                        " text is attached automatically -- check claims against what a"
                        " source actually says without pasting it."
                    ),
                },
                "questions": {
                    "type": "array",
                    "description": "1-4 named judgment questions, answered together in one pass.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": 'Short id for the answer, e.g. "a_beats_b" or "figure_supported".',
                            },
                            "type": {
                                "type": "string",
                                "enum": ["choice", "score", "noul"],
                                "description": (
                                    "noul = yes/no question returning yes-probability"
                                    " (criteria optional); choice = pick one option from"
                                    " criteria's keys (criteria REQUIRED); score = grade"
                                    " against criteria's ordered legend (criteria REQUIRED)."
                                ),
                            },
                            "instructions": {
                                "type": "string",
                                "description": (
                                    'The concrete question to judge, e.g. "Do sources 3 and 7'
                                    ' agree on the 2025 revenue figure?"'
                                ),
                            },
                            "criteria": {
                                "description": (
                                    "REQUIRED for choice and score, optional for noul.  "
                                    "choice: object mapping option name -> short description"
                                    ' (>=2 options, include an "other" fallback); score:'
                                    " ordered legend ARRAY of 3-7 strings from low to high"
                                    ' (e.g. ["low", "medium", "high"]); noul: omit, or'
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
                        "required": ["name", "type", "instructions"],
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


_TYPE_ALIASES = {
    "noul": "noul",
    "bool": "noul",
    "boolean": "noul",
    "yes_no": "noul",
    "yes/no": "noul",
    "yesno": "noul",
    "choice": "choice",
    "select": "choice",
    "pick": "choice",
    "score": "score",
    "rating": "score",
    "scale": "score",
}


def parse_evaluate_call(
    call: dict[str, t.Any],
) -> tuple[str, dict[str, dict[str, t.Any]], list[str], list[int]] | None:
    """The ``(state, wire questions, image urls, source numbers)`` tuple,
    or ``None`` when unusable -- the backwards-compatible thin wrapper
    over :py:func:`parse_evaluate_detailed` (the handler uses the detailed
    form so its error feed names the REAL broken field)."""
    parsed, _problems = parse_evaluate_detailed(call)
    return parsed


def _parse_one_question(raw: t.Any, index: int) -> tuple[str, dict[str, t.Any] | None, str | None]:
    """One raw question -> ``(name, wire question | None, problem | None)``:
    aliases normalize, choice/score criteria are validated HERE so a bad
    shape is reported by name instead of silently dropped downstream."""
    if not isinstance(raw, dict):
        return "", None, f"question #{index + 1} is not an object -- skipped"
    name = str(raw.get("name") or "").strip()[:64] or f"q{index + 1}"
    qtype = _TYPE_ALIASES.get(str(raw.get("type") or "").strip().lower(), "")
    if not qtype:
        return (
            name,
            None,
            (
                f'question "{name}": unsupported type "{raw.get("type")}" -- use "noul"'
                ' (yes/no probability), "choice" (pick an option) or "score" (ordered scale)'
            ),
        )
    criteria = raw.get("criteria")
    if qtype == "choice" and (not isinstance(criteria, dict) or len(criteria) < 2):
        return (
            name,
            None,
            (
                f'question "{name}" (choice): criteria must be an object mapping at least 2'
                ' option names to short descriptions (e.g. {"a": "first option", "b": "second option"})'
            ),
        )
    if qtype == "score" and (not isinstance(criteria, list) or len(criteria) < 2):
        return (
            name,
            None,
            (
                f'question "{name}" (score): criteria must be an ordered legend array of'
                ' 3-7 strings from low to high (e.g. ["low", "medium", "high"])'
            ),
        )
    question: dict[str, t.Any] = {"type": qtype}
    instructions = str(raw.get("instructions") or "").strip()[:400]
    if instructions:
        question["instructions"] = instructions
    raw_q_images = raw.get("images")
    if isinstance(raw_q_images, (list, tuple)) and raw_q_images:
        question["images"] = [str(url or "").strip() for url in raw_q_images if str(url or "").strip()][
            : decision.MAX_IMAGES
        ]
    if isinstance(criteria, (dict, list)) and criteria:
        question["criteria"] = criteria
    return name, question, None


def parse_evaluate_detailed(
    call: dict[str, t.Any],
) -> tuple[tuple[str, dict[str, dict[str, t.Any]], list[str], list[int]] | None, list[str]]:
    """``(parsed, problems)``: ``parsed`` is ``None`` only when NOTHING
    can run (no material, or zero usable questions); ``problems`` lists
    every missing piece or skipped question BY NAME and reason, so a
    malformed question never masquerades downstream as "the decision
    model is unavailable".  Common ``type`` synonyms (``boolean``,
    ``bool``, ``yes_no``...) normalize to the wire's ``noul``."""
    try:
        args = raw_args(call)
    except Exception:  # pylint: disable=broad-except
        return None, ["arguments were not a valid JSON object"]
    state = str(args.get("state") or "").strip()
    raw_refs = args.get("sources")
    refs = [_as_n(item) for item in raw_refs][:MAX_REFS] if isinstance(raw_refs, (list, tuple)) else []
    refs = [n for n in refs if n > 0]
    raw_images = args.get("images")
    images = (
        [str(url).strip() for url in raw_images if str(url or "").strip()][: decision.MAX_IMAGES]
        if isinstance(raw_images, (list, tuple))
        else []
    )
    problems: list[str] = []
    if not state and not refs:
        problems.append(
            "missing material: pass state (a compact excerpt or the options"
            " side by side) OR sources (gathered source numbers like [3, 7])"
        )
    raw_questions = args.get("questions")
    if isinstance(raw_questions, dict):
        raw_questions = [{**(q if isinstance(q, dict) else {}), "name": name} for name, q in raw_questions.items()]
    questions: dict[str, dict[str, t.Any]] = {}
    if not isinstance(raw_questions, list) or not raw_questions:
        problems.append("questions must be a non-empty array of 1-4 question objects")
    else:
        if len(raw_questions) > 4:
            problems.append(f"only the first 4 questions run in one pass ({len(raw_questions)} given)")
        for index, raw in enumerate(raw_questions[:4]):
            name, question, problem = _parse_one_question(raw, index)
            if problem:
                problems.append(problem)
            elif question is not None and name:
                questions[name] = question
    fatal = not questions or (not state and not refs)
    parsed = None if fatal else (state[:STATE_CHARS], questions, images, refs)
    return parsed, problems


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
