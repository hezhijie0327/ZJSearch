# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the small structured completions around the run.

Each is ONE ``llm.json_completion`` call with a narrow JSON schema and a
FAIL-OPEN contract -- a broken completion must never block research: the
budget-tail extension and the post-``settle`` title and related-questions
fallbacks.  ``sanitize_questions`` is shared with the wire layer: the
mid-run ``ask_user`` tool arguments are the same untrusted shape.

No gate runs BEFORE the first turn: whether a question needs research,
clarification or a deliverable is the model's own judgment (the
``direct_answer`` / ``ask_user`` / ``set_deliverable`` control tools).
"""

import typing as t

from searx.zjsearch.ai.llm import jsongate
from searx.zjsearch.ai.prompts import spine

_RELATED_SCHEMA: dict[str, t.Any] = {
    "type": "object",
    "properties": {"questions": {"type": "array", "items": {"type": "string"}}},
    "required": ["questions"],
    "additionalProperties": False,
}

_EXTEND_SCHEMA: dict[str, t.Any] = {
    "type": "object",
    "properties": {
        "extend": {"type": "boolean"},
        "rounds": {"type": "integer"},
        "reason": {"type": "string"},
    },
    "required": ["extend"],
    "additionalProperties": False,
}


def extend_budget_gate(
    cfg: dict[str, t.Any],
    question: str,
    rounds: int,
    facts: list[dict[str, t.Any]],
    gaps: list[dict[str, t.Any]],
    account: t.Any = None,
) -> tuple[int, str]:
    """The budget tail's extension -- ONE structured completion over the ledger's
    live state: genuinely mid-flight research with material open gaps
    earns more rounds; a closed ledger (or one the gathered facts already
    answer) wraps to the writer.  Returns ``(extra_rounds, reason)`` --
    ``(0, "")`` on any skip/failure: fail-open wraps the run, never
    blocks it.  The caller clamps ``extra`` by mode."""
    open_gaps = [str(g.get("q") or "").strip() for g in gaps if g.get("status") == "open" and g.get("q")]
    active_facts = sum(1 for f in facts if f.get("status") == "active")
    gap_lines = "\n".join(f"- gap: {gap}" for gap in open_gaps) or "- (no open gaps)"
    ledger = f"{gap_lines}\n- established facts: {active_facts}\n- research rounds spent: {rounds}"
    messages = [
        {
            "role": "system",
            "content": """\
You are the budget gate of an AI research run: the run's research
budget just ran out and you decide whether it extends.  Extend ONLY
when the ledger's open gaps are genuinely material to the question AND
live searching is visibly mid-flight (recent rounds kept yielding new
sources) -- more rounds must buy real answer quality, not polish.  Wrap
(extend=false) when the gathered facts already answer the question, the
gaps are nice-to-have, or the rounds have gone stale.  When extending,
size the grant to what the gaps actually need (a couple of rounds per
material gap, never a blanket doubling).  Output ONLY a JSON object:
{"extend": true, "rounds": <int>, "reason": "<one line>"} or {"extend":
false, "reason": "<one line>"}.""",
        },
        {
            "role": "user",
            "content": spine.block("q", question) + "\n" + spine.block("ledger", ledger),
        },
    ]
    value, _usage = jsongate.json_completion(cfg, messages, "extend_budget", _EXTEND_SCHEMA, account=account)
    if not value or not isinstance(value.get("extend"), bool) or not value["extend"]:
        return 0, ""
    try:
        extra = int(value.get("rounds") or 0)
    except (TypeError, ValueError):
        return 0, ""
    return max(1, min(extra, 24)), str(value.get("reason") or "").strip()[:300]


def sanitize_questions(raw_items: t.Any) -> list[dict[str, t.Any]]:
    """The wire shape of clarify questions: q + single/multi + 2-4 short
    options, capped at 3 questions -- shared by the clarify gate and the
    mid-run ask_user tool (untrusted model output on both paths)."""
    questions: list[dict[str, t.Any]] = []
    for raw in (raw_items or [])[:3]:
        if not isinstance(raw, dict) or not str(raw.get("q") or "").strip():
            continue
        options = [str(o).strip()[:80] for o in (raw.get("options") or []) if str(o).strip()][:4]
        questions.append(
            {
                "q": str(raw.get("q")).strip()[:200],
                "type": "multi" if str(raw.get("type") or "").strip() == "multi" else "single",
                "options": options,
            }
        )
    return questions


def generate_title(
    cfg: dict[str, t.Any],
    question: str,
    answer: str,
    lang: str,
    outline_title: str | None = None,
    account: t.Any = None,
) -> str | None:
    """The settle-tail's TITLE generation (the fallback when the writer's
    own fence title is missing or failed the decision gate): one small
    completion returns a short noun phrase -- ``None`` on any failure
    (the client keeps its mechanical derive)."""
    hint = f"\nThe report document is titled: {outline_title} (stay consistent with it)." if outline_title else ""
    messages = [
        {
            "role": "system",
            "content": """\
Name a research thread. Output ONLY a JSON object, no prose, no
markdown, no code fences: {"title": "<title>"} -- ONE short noun phrase
(8-20 characters) in the question's language, specific to the subject.
TRANSFORM the question into a topic, never restate it: "纸飞机哪种折法
飞得最远" -> "纸飞机的飞行距离对比"; "who invented the paperclip" ->
"Paperclip invention history".  Not generic ("research report",
"survey"), not a question, no quotes, no trailing punctuation.""",
        },
        {
            "role": "user",
            "content": f"Question: {question}\n\nAnswer head:\n{answer[:800]}{hint}\n\nLanguage: {lang}",
        },
    ]
    try:
        value, _usage = jsongate.json_completion(cfg, messages, "thread_title", {"type": "object"}, account=account)
    except Exception:  # pylint: disable=broad-except
        return None
    title = str((value or {}).get("title") or "").strip().strip('"“”')
    return title[:40] or None


def related_questions(cfg: dict[str, t.Any], question: str, answer: str, lang: str, account: t.Any = None) -> list[str]:
    """Three follow-up questions for the Related section -- one small
    structured completion after the answer settles; empty on any
    failure."""
    messages = [
        {
            "role": "system",
            "content": (
                "Suggest 3 follow-up questions a reader of this answer would"
                " genuinely ask next.  Ground every question in THIS answer's"
                " specific subject (never generic 'tell me more'): one deepens"
                " its most interesting or surprising point, one is a practical"
                " next step or decision question, and one broadens with a"
                " comparison or adjacent angle -- three clearly DIFFERENT"
                " questions, never near-duplicates and never re-asking what"
                " the answer already settled.  Each is short (about a dozen"
                " words at most), self-contained and ends with a question mark"
                " in the requested language.  Output ONLY a JSON object, no"
                ' prose, no code fences: {"questions": ["...", "...", "..."]}'
            ),
        },
        {
            "role": "user",
            "content": (
                f"Question: {question}\n\nAnswer given:\n{answer[:1200]}\n\n" f"Language for the questions: {lang}"
            ),
        },
    ]
    value, _usage = jsongate.json_completion(cfg, messages, "related_questions", _RELATED_SCHEMA, account=account)
    items = (value or {}).get("questions")
    if not isinstance(items, list):
        return []
    return [str(item).strip()[:200] for item in items if isinstance(item, str) and item.strip()][:3]
