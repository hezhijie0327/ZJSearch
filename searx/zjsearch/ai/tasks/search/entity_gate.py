# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The deliverable-ENTITY gate (the single-write counterpart of the
report outline's ``entities`` screen).

A request like "build the recommendation for Cytiva on RCX's pipelines"
decomposes naturally into facets about RCX -- the plan never studies
Cytiva itself, and the answer recommends for an actor it never
researched.  On the FIRST ``update_plan`` this gate (fail-open
everywhere) extracts the deliverable entities from question +
attachment heads (one small json completion), screens them against the
plan's subtask titles with the task card's term matcher (zero model
cost), and -- for the uncovered ones -- fills
``state.deliverable_entities`` (the plan_review's ``plan_complete``
question and the next rounds' follow-through read it) and returns a
feed note telling the model to close the gap itself (add subtasks or
delegate ``delegate_research`` -- the harness shows the blind spot, the
model owns the plan)."""

import logging
import time
import typing as t

from searx.zjsearch.ai.llm import decision_view, jsongate
from searx.zjsearch.ai.tasks.search.coverage import Coverage

logger = logging.getLogger(__name__)

MAX_ENTITIES = 4
"""Extraction cap for the single-write pass (the report outline allows
more; a chat-shaped answer rests on fewer external actors)."""

_ATTACH_HEAD = 2_000
"""Per-attachment head inside the extraction prompt."""

_EXTRACT_SYSTEM = """\
Extract from the research request the DELIVERABLE ENTITIES: up to 4
named entities the final answer will make claims or recommendations
ABOUT, but that the request does not directly ask to research -- a
counterpart, competitor, customer, technology or market the
recommendations rest on (when the request asks for "opportunities for
X", X itself belongs here unless one of the subtasks already studies
X).  Only entities a web search could profile; skip generic concepts.
Respond with ONLY: {"entities": [{"name": "...", "why": "..."}, ...]}"""

_EXTRACT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "why": {"type": "string"}},
                "required": ["name"],
            },
        }
    },
    "required": ["entities"],
}


def _extract(
    cfg: dict[str, t.Any], question: str, attached_files: list[dict[str, str]], account: t.Any = None
) -> list[dict[str, str]]:
    """One small json completion: the deliverable entities of this
    request.  ``[]`` on any failure (fail-open)."""
    from searx.zjsearch.ai.prompts import spine  # pylint: disable=import-outside-toplevel

    user = spine.block("question", question[:1500])
    for file in attached_files or []:
        text = str(file.get("text") or "")[:_ATTACH_HEAD]
        if text:
            user += f'\n<attachment name="{file.get("name") or "attachment"}">\n{text}\n</attachment>'
    try:
        value, _usage = jsongate.json_completion(
            cfg,
            [{"role": "system", "content": _EXTRACT_SYSTEM}, {"role": "user", "content": user}],
            "deliverable_entities",
            _EXTRACT_SCHEMA,
            account=account,
        )
    except Exception as exc:  # pylint: disable=broad-except
        logger.debug("zjsearch entity_gate: extraction failed: %r", exc)
        return []
    out: list[dict[str, str]] = []
    for raw in (value or {}).get("entities") or []:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name") or "").strip()[:80]
        if name:
            out.append({"name": name, "why": str(raw.get("why") or "").strip()[:200]})
        if len(out) >= MAX_ENTITIES:
            break
    return out


def _uncovered(entities: list[dict[str, str]], task_titles: list[str]) -> list[str]:
    """Entity names no subtask title comes near (the task card's own
    bidirectional-containment matcher -- the same matcher provenance
    uses)."""
    plan_terms: list[str] = []
    for title in task_titles:
        plan_terms.extend(Coverage.match_terms(title))
    out: list[str] = []
    for entity in entities:
        terms = Coverage.match_terms(str(entity.get("name") or ""))
        if not terms:
            continue
        if not any(a in b or b in a for a in terms for b in plan_terms):
            out.append(str(entity.get("name") or ""))
    return out


def run_once(state: t.Any, items: list[dict[str, str]]) -> str | None:
    """The handlers' update_plan hook: ONCE per run, extract + screen +
    note.  Returns the feed note for uncovered entities (``None`` when
    everything is covered or the gate is skipped)."""
    if getattr(state, "entity_gate_done", False):
        return None
    state.entity_gate_done = True
    question = str(getattr(state, "question_held", "") or "")
    if not question:
        return None
    started = time.monotonic()
    entities = _extract(state.cfg, question, list(getattr(state, "attached_files", []) or []), account=state.account)
    if not entities:
        return None
    uncovered = _uncovered(entities, [str(item.get("title") or "") for item in items])
    state.deliverable_entities = uncovered
    names = [str(entity.get("name") or "") for entity in entities]
    # THE NAMED-VERDICT-MAP: every decision speaks the ONE protocol
    # (answer: {name: choice|score|noul}) -- keys use the task_N
    # convention so the generic renderer resolves each row's label from
    # the target's " / " title sequence (the entity names), and
    # record_questions carries the richer why-text.  The old custom
    # entities/uncovered fields rendered an EMPTY expanded card (the
    # renderer's map path needs `answer`).
    entity_choices = {
        f"task_{index}": {
            "type": "choice",
            "choice": "uncovered" if name in uncovered else "covered",
            "probabilities": {
                "covered": 0.0 if name in uncovered else 1.0,
                "uncovered": 1.0 if name in uncovered else 0.0,
            },
            "confidence": 1.0,
        }
        for index, name in enumerate(names)
    }
    state.judgments.append(
        {
            "id": decision_view.stable_decision_id(
                "entity_coverage", {"question": question[:200], "names": names, "uncovered": uncovered}
            ),
            "purpose": "entity_coverage",
            "question": "Deliverable entities the answer makes claims about; screened against the plan",
            "target": " / ".join(names)[:200],
            "answer": entity_choices,
            "record_questions": [
                {
                    "name": f"task_{index}",
                    "instructions": (f"{name} -- {entities[index].get('why')}" if entities[index].get("why") else name)[
                        :200
                    ],
                }
                for index, name in enumerate(names)
            ],
            "view": decision_view.build_decision_view(
                [
                    decision_view.choice_view_item(
                        f"task_{index}",
                        name,
                        str(entity_choices[f"task_{index}"]["choice"]),
                        probabilities=entity_choices[f"task_{index}"]["probabilities"],
                        polarity="for",
                        status="pass" if name not in uncovered else "warn",
                        note=str(entities[index].get("why") or ""),
                        confidence=1.0,
                    )
                    for index, name in enumerate(names)
                ]
            ),
            "ms": int((time.monotonic() - started) * 1000),
        }
    )
    if not uncovered:
        return None
    names = "; ".join(uncovered[:3])
    return f"""\
(deliverable coverage: the final answer will make claims about {names}
-- NO subtask researches them. Add a subtask for each via update_plan
(or delegate a delegate_research): their basic sourced facts must be
among the gathered sources before the research ends.)"""
