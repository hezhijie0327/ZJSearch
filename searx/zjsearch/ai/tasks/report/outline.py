# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The report OUTLINE: one structured completion turns the (already
clarified) question into the report's section skeleton -- the
``set_deliverable`` flip mints one mid-run.  Fail-open: a dead transport
or a malformed skeleton returns ``None``.  :func:`restored_outline`
re-validates a CONTINUE's stored skeleton and :func:`parse_template`
validates a template for the rail's picker."""

import logging
import typing as t

from searx.zjsearch.ai.llm import jsongate
from searx.zjsearch.ai.prompts import deck as deck_prompts
from searx.zjsearch.ai.prompts import report as report_prompts
from searx.zjsearch.ai.prompts import spine

logger = logging.getLogger(__name__)

MAX_SECTIONS = 8
MIN_SECTIONS = 3

_ATTACHMENT_HEAD = 3_000
"""Per-attachment head inside the outline gate's user message: the
attachment may BIND the deliverable's structure (a framework, a house
format), so the skeleton editor must see what the question points at."""


def build_outline(  # pylint: disable=too-many-arguments, too-many-positional-arguments
    cfg: dict[str, t.Any],
    question: str,
    lang: str,
    clarified: str,
    account: t.Any = None,
    attachments: list[dict[str, str]] | None = None,
    prior_topics: list[str] | None = None,
    deck: bool = False,
    tz: str | None = None,
) -> dict[str, t.Any] | None:
    """The skeleton: ``{title, subtitle, sections: [{id, title, brief,
    key_questions, status}], entities: [{name, why}]}`` -- ids minted
    here (``s1``...).  ``attachments`` ride
    as heads (they may bind the deliverable's structure);
    ``prior_topics`` is the KNOWLEDGE BASE's metadata recall (titles
    only -- the red line: never content).  ``deck`` switches the gate's
    system prompt to the SLIDE-DECK wording (chapters that become 1-4
    slides) -- the skeleton SHAPE is shared.  ``None`` on any failure."""
    system = "\n".join(
        [
            spine.today_line(tz),
            deck_prompts.DECK_OUTLINE_SYSTEM if deck else report_prompts.OUTLINE_SYSTEM,
            spine.language_directive(lang),
        ]
    )
    user = spine.block("question", question[:2000])
    if clarified:
        user += f"\n<clarified_direction>{clarified}</clarified_direction>"
    user += _prior_topics_block(prior_topics)
    for file in attachments or []:
        text = str(file.get("text") or "")[:_ATTACHMENT_HEAD]
        if not text:
            continue
        name = str(file.get("name") or "attachment")
        user += f'\n<attachment name="{name}">\n{text}\n</attachment>'
    try:
        value, _usage = jsongate.json_completion(
            cfg,
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "deck_outline" if deck else "report_outline",
            report_prompts.OUTLINE_SCHEMA,
            account=account,
        )
    except Exception as exc:  # pylint: disable=broad-except
        logger.warning("zjsearch report: outline gate failed: %r", exc)
        return None
    return _parse_outline(value, question)


def _parse_outline(value: t.Any, question: str) -> dict[str, t.Any] | None:
    """The shared skeleton validation (free outline + template
    instantiation land here): sections sanitized and id-stamped, the
    deliverable entities capped."""
    if not isinstance(value, dict):
        return None
    raw_sections = value.get("sections")
    if not isinstance(raw_sections, list):
        return None
    sections: list[dict[str, t.Any]] = []
    for raw in raw_sections[:MAX_SECTIONS]:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()[:120]
        brief = str(raw.get("brief") or "").strip()[:300]
        if not title:
            continue
        questions = [str(q).strip()[:200] for q in (raw.get("key_questions") or []) if str(q).strip()][:3]
        sections.append(
            {
                "id": f"s{len(sections) + 1}",
                "title": title,
                "brief": brief,
                "key_questions": questions,
                "status": "pending",
            }
        )
    if len(sections) < MIN_SECTIONS:
        return None
    return {
        "title": str(value.get("title") or "").strip()[:160] or question[:80],
        "subtitle": str(value.get("subtitle") or "").strip()[:200],
        "sections": sections,
    }


def restored_outline(value: t.Any, question: str) -> dict[str, t.Any] | None:
    """A CONTINUE's stored outline re-validated through the shared
    sanitizer -- the interrupted report's TOC travels back with the
    resume payload and the document keeps the skeleton the user already
    saw, instead of a fresh gate completion minting a different one
    mid-thread.  The stored template NAME (the output-structure card's
    identity face) rides along when the client sent it.  ``None``
    (re-mint) on
    anything malformed."""
    outline = _parse_outline(value, question)
    if outline is not None:
        name = str(value.get("template") or "").strip()[:80]
        if name:
            outline["template"] = name
    return outline


def parse_template(payload: t.Any) -> dict[str, t.Any] | None:
    """The sanitized report TEMPLATE out of the request payload (the
    client carries presets AND user-defined templates in the body -- the
    server stays stateless): ``{name, sections: [{title, brief?,
    key_questions?, optional?}]}``, 2-10 sections.  ``None`` on any
    malformed shape (the run falls back to the free outline)."""
    if not isinstance(payload, dict):
        return None
    raw_sections = payload.get("sections")
    if not isinstance(raw_sections, list) or not 2 <= len(raw_sections) <= 10:
        return None
    sections: list[dict[str, t.Any]] = []
    for raw in raw_sections:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()[:120]
        if not title:
            continue
        sections.append(
            {
                "title": title,
                "brief": str(raw.get("brief") or "").strip()[:300],
                "key_questions": [str(q).strip()[:200] for q in (raw.get("key_questions") or []) if str(q).strip()][:3],
                "optional": bool(raw.get("optional")),
            }
        )
    if len(sections) < 2:
        return None
    return {
        "name": str(payload.get("name") or "").strip()[:80] or "template",
        "id": str(payload.get("id") or "").strip()[:80],
        "shape": "deck" if str(payload.get("shape") or "").strip() == "deck" else "report",
        "sections": sections,
    }


def _prior_topics_block(topics: list[str] | None) -> str:
    """The knowledge base's METADATA recall (titles only -- the research
    feed's red line stays): the plan may build on, refresh, or explicitly
    differentiate from the adjacent past work; the sources themselves
    join at the writer phase (history_sources)."""
    clean = [str(topic).strip()[:120] for topic in (topics or []) if str(topic).strip()]
    if not clean:
        return ""
    lines = "\n".join(f"- {topic}" for topic in clean[:8])
    parts = [
        "",
        "<prior_research_topics>",
        "The user's PAST research sessions already covered these adjacent",
        "topics (titles only):",
        lines,
        "Consider whether the plan builds on, refreshes, or deliberately",
        "differentiates from them -- this is metadata, not material.",
        "</prior_research_topics>",
        "",
    ]
    return "\n".join(parts)
