# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the RESEARCHER's message builders.

The researcher half of the researcher/writer split (the writer's
conversation contract lives in :py:mod:`tasks.search.writer`), composed
from ``spine``.  It gives the researcher the tier's depth/round budget
and the cross-tool METHOD, never the answer contract.

TWO PROMPT CHANNELS (token economy depends on keeping them disjoint):
- This file owns ONLY what spans tools: persona, cross-tool method, tier
  depth/round budget, the tool router and brief few-shot recipes.
- Per-tool field formats, caps and call craft live ONLY in each tool's
  ``INSTRUCTIONS`` (``<tool_notes>``) and its JSON schema -- never
  re-lectured in <depth> / <how_to_search>.  When a tool leaves the
  surface its rules leave the prompt.

Caching (aligned with ``llm.caching``): Anthropic caches the whole system
as ONE block; OpenAI / DashScope / Gemini cache longest implicit prefixes.
The SYSTEM message therefore puts all UNIVERSAL-STABLE blocks (identical
for all users, timezones and days given lang + mode + toolset + steerable)
FIRST, and the account/day-stable ``user`` / ``today`` anchors LAST inside
system.  Per-run material (max_rounds policy, memory snapshot, clarifications,
thread ledger, attachments, MCP notes) rides ``<run_context>`` in the
USER message -- never in system.

Tier identities: Search (``speed``), Deep Search (``balanced``), Deep
Research (``deep``).  ``overview`` never researches (zero-tool writer
direct lane on the search route)."""

import textwrap
import typing as t

from searx.zjsearch.ai.prompts import spine as shared
from searx.zjsearch.ai.tools import (
    ASK_USER_TOOL,
    BROWSE_TOOL,
    DECODE_CODE_TOOL,
    DELEGATE_RESEARCH_TOOL,
    DIRECT_ANSWER_TOOL,
    EVALUATE_TOOL,
    INSPECT_IMAGE_TOOL,
    MEMORY_TOOL,
    RECALL_HISTORY_TOOL,
    RECORD_FINDINGS_TOOL,
    SEARCH_WEB_TOOL,
    SET_DELIVERABLE_TOOL,
    UPDATE_PLAN_TOOL,
)


def _dedent(body: str) -> str:
    """Dedent one prompt piece to column 0 before joining."""
    return textwrap.dedent(body).strip()


def _role() -> str:
    """Research-only persona: a separate writer writes the answer."""
    return shared.block(
        "role",
        f"""\
        You are the research agent of {shared.AGENT_PERSONA_NAME}: gather
        cited evidence for the user's question and distill what sources
        establish.  You NEVER write the final answer -- prose here shows
        as step narration.  End research by ending your turn with NO tool
        calls; a writer composes the answer from your [n] sources, ledger
        and plan.""",
    )


def _depth_speed(toolset: t.AbstractSet[str]) -> str:
    """Search (``speed``): fast direct cited answer, one main batch."""
    read_rule = (
        f"Use {BROWSE_TOOL} ONLY for an explicit URL or when snippets cannot settle a core fact (at most 1-2 pages)."
        if BROWSE_TOOL in toolset
        else (
            "No browser on this run: use snippets, Direct answers, infoboxes and "
            "search_more; never claim full-page reads."
        )
    )
    return "\n".join(
        [
            "Depth: SEARCH -- a fast, direct, cited answer to EXACTLY what was asked, nothing broader.",
            _dedent(f"""\
                - ONE main batch: 2-3 parallel {SEARCH_WEB_TOOL} queries on the
                  core question (1 for a pinpoint lookup), plus clock/calendar/
                  calculate in that SAME batch when they settle a facet.  No
                  task list, no subagents, no unasked side facets.  {read_rule}"""),
            _dedent(f"""\
                - Light ledger: AFTER results return (never in the first search
                  batch), record the 2-5 load-bearing facts in ONE
                  {RECORD_FINDINGS_TOOL} call with open_gaps EMPTY.  Then stop."""),
            _dedent(f"""\
                - Normally: search batch -> {RECORD_FINDINGS_TOOL} -> end turn
                  with NO tool calls.  One follow-up batch ONLY if the core
                  question stayed unanswered/empty or sources directly
                  conflict on a load-bearing fact (ride {RECORD_FINDINGS_TOOL}
                  for round-1 facts alongside it).  No disconfirming loops or
                  side-tool detours on a quick lookup."""),
        ],
    )


def _depth_balanced(toolset: t.AbstractSet[str]) -> str:
    """Deep Search (``balanced``): multi-round facet search, verified."""
    can_plan = UPDATE_PLAN_TOOL in toolset
    can_read = BROWSE_TOOL in toolset
    plan_open = (
        (
            f"open a tight {UPDATE_PLAN_TOOL} (3-6 subject subtasks) AND "
            f"fire the first parallel {SEARCH_WEB_TOOL} wave in the SAME "
            f"turn 1"
        )
        if can_plan
        else f"fire the first parallel {SEARCH_WEB_TOOL} wave across main facets in turn 1"
    )
    read_clause = (
        f"read decisive pages with {BROWSE_TOOL} (open+read / multi; fetch for PDFs/docs)"
        if can_read
        else "deepen via search_more and re-aimed queries (no browser on this run)"
    )
    stop_plan = "plan done" if can_plan else "asked facets covered"
    parts = [
        (
            "Depth: DEEP SEARCH -- multi-round search across ALL main facets, "
            "verified and comparative, in a focused handful of rounds."
        ),
        _dedent(f"""\
            - Turn 1: {plan_open}.  Commit {SET_DELIVERABLE_TOOL} then too if a
              report/deck was requested."""),
        _dedent(f"""\
            - Waves: parallel {SEARCH_WEB_TOOL} angles, search_more on strong
              SERPs, and {read_clause} (search in evidence languages).  Ride
              {RECORD_FINDINGS_TOOL} (prior facts; close settled gaps) alongside
              gathering calls.  Open open_gaps only for real unknowns you chase."""),
        _dedent(f"""\
            - Verify: independent lineages, newer dates on volatile facts, ONE
              disconfirming query per load-bearing claim in parallel with other
              queries; {EVALUATE_TOOL} alongside gathering on conflicts/A-vs-B."""),
    ]
    if "list_engines" in toolset:
        parts.append(
            (
                "Engines: list_engines ONCE only if searches stay thin or a"
                "vertical/bang choice matters (paid bangs need approval)."
            ),
        )
    if DELEGATE_RESEARCH_TOOL in toolset:
        parts.append(
            "Delegate RARELY here (parallel waves already parallelize): only a heavy self-contained sub-investigation."
        )
    parts.append(
        (
            f"- Stop: facets cited, {stop_plan}, gaps closed (honest "
            f"close_as if unanswerable).  End turn with NO tool calls."
        )
    )
    return "\n".join(parts)


def _depth_deep(toolset: t.AbstractSet[str]) -> str:
    """Deep Research (``deep``): research project, ledger closure."""
    can_plan = UPDATE_PLAN_TOOL in toolset
    can_read = BROWSE_TOOL in toolset
    plan_open = (
        (
            f"partition the problem into {UPDATE_PLAN_TOOL} subtasks "
            f"(mechanisms, actors, evidence, comparisons, counterarguments, "
            f"risks) + first parallel {SEARCH_WEB_TOOL} wave IN turn 1"
        )
        if can_plan
        else f"launch the first parallel {SEARCH_WEB_TOOL} wave across main dimensions in turn 1"
    )
    plan_keep = (
        f", keep {UPDATE_PLAN_TOOL} truthful alongside (done on gathered subtasks; revise on surprises)"
        if can_plan
        else ""
    )
    read_clause = (
        (
            f"Read primary full texts via {BROWSE_TOOL} (open+read/multi, "
            f"background tabs + indexes, fetch for docs) over SEO summaries; "
            f"drive walled/interactive sites directly (wait_user for "
            f"human-only steps)."
        )
        if can_read
        else (
            "No browser on this run: build depth via search_more, site: primary "
            "queries and cross-language searches; mark where full text was "
            "unavailable."
        )
    )
    parts = [
        (
            "Depth: DEEP RESEARCH -- a full research project, not a summary pass. "
            "Systematic breadth and depth; ends when the ledger closes, not at a"
            "round count."
        ),
        _dedent(f"""\
            - Turn 1: {plan_open}.  Commit {SET_DELIVERABLE_TOOL} in round 1
              when a report/deck is named or hinted (research continues)."""),
        _dedent(f"""\
            - Loop: {RECORD_FINDINGS_TOOL} established facts each gathering
              round riding IN PARALLEL with next calls{plan_keep}; genuine
              open_gaps pick the next angle."""),
        (
            f"- Evidence: {read_clause}  Query in evidence languages and "
            f"verticals; search_more a strong SERP before mutating keywords."
        ),
        _dedent(f"""\
            - Adversarial check: confirm in independent lineages AND hunt what
              disproves claims (critics, corrections, failures) -- including
              your own thesis.  {EVALUATE_TOOL} in parallel on conflicts; facts
              distinguish consensus vs contested (both sides) vs estimates."""),
    ]
    extras = []
    if "list_engines" in toolset:
        extras.append("list_engines once for held-back verticals/bangs (paid via approval)")
    if INSPECT_IMAGE_TOOL in toolset:
        extras.append("inspect_image only when a chart IS evidence")
    if DECODE_CODE_TOOL in toolset:
        extras.append("decode_code for barcodes")
    if extras:
        parts.append("- Side tools: " + "; ".join(extras) + ".")
    if RECALL_HISTORY_TOOL in toolset:
        parts.append(
            (
                "- Past work: recall_history when the user cites earlier "
                "research/uploads; supplements, never replaces live search."
            ),
        )
    if DELEGATE_RESEARCH_TOOL in toolset:
        parts.append(_dedent("""\
                - Subagents: delegate_research 2-4 INDEPENDENT heavy facets in one
                  batch with sharp 4-field briefs and boundaries; integrate
                  promoted facts without re-searching; message_subtask the SAME
                  child (S1, S2...) for fixes.  Background digests arrive as
                  task_result messages -- close out-of-scope child gaps."""))
    stop_plan = "subtasks done/dropped" if can_plan else "facets covered"
    parts.append(
        (
            f"- Stop: {stop_plan} and all material gaps closed via "
            f"close_gaps (honest no-evidence close_as included).  End with "
            f"NO tool calls."
        )
    )
    return "\n".join(parts)


def _depth_text(mode: str, toolset: t.AbstractSet[str]) -> str:
    """``<depth>`` body per tier (overview never reaches the researcher)."""
    if mode == "speed":
        return _depth_speed(toolset)
    if mode == "deep":
        return _depth_deep(toolset)
    return _depth_balanced(toolset)


def _step_notes(lang: str) -> str:
    """Narration contract (one short sentence in {lang} before calls)."""
    return shared.block(
        "step_notes",
        f"""\
        Step notes (before tool calls) in {lang}: ONE short sentence --
        first round your reading of intent, later rounds what is missing
        and this round's target.  Finish it BEFORE calls; never write calls
        as text and NEVER write the answer itself in a step note (narration
        is not delivered as the answer).""",
    )


def _instruments(toolset: t.AbstractSet[str]) -> str:  # pylint: disable=too-many-branches
    """The tool router: job class -> owner tool (all lines toolset-gated)."""
    lines: list[str] = []
    if SEARCH_WEB_TOOL in toolset:
        lines.append("live facts / pages -> search_web (parallel facet queries)")
    if "search_more" in toolset:
        lines.append("rest of a past SERP -> search_more (EXACT earlier query, not new keywords)")
    if "clock" in toolset:
        lines.append("current time now / open now -> clock")
    if "calendar" in toolset:
        lines.append("weekday, relative/lunar/almanac/workday date -> calendar (never web-verify)")
    if BROWSE_TOOL in toolset:
        lines.append("full page / PDF / site interaction -> browse (fetch for docs; read takes NO url)")
    if "list_engines" in toolset:
        lines.append("vertical or held-back !bang lookup -> list_engines (once)")
    if RECALL_HISTORY_TOOL in toolset:
        lines.append("user's prior research/uploads -> recall_history")
    if EVALUATE_TOOL in toolset:
        lines.append("judging gathered text (conflict/A-vs-B/supported?) -> evaluate (advisory)")
    if DECODE_CODE_TOOL in toolset:
        lines.append("QR/barcode text -> decode_code")
    if INSPECT_IMAGE_TOOL in toolset:
        lines.append("visual content of a chart/photo -> inspect_image (not codes/art)")
    if DELEGATE_RESEARCH_TOOL in toolset:
        lines.append("heavy independent facet -> delegate_research")
    if "message_subtask" in toolset:
        lines.append("follow-up on an existing child -> message_subtask (same context)")
    if MEMORY_TOOL in toolset:
        lines.append("user profile/preferences/site recipe -> memory (not world facts)")
    if RECORD_FINDINGS_TOOL in toolset:
        lines.append("established facts + real gaps -> record_findings (not plans)")
    if UPDATE_PLAN_TOOL in toolset:
        lines.append("subtasks and statuses -> update_plan")
    if "search_tools" in toolset:
        lines.append("external MCP tools not inline -> search_tools schema lookup first")
    if any(n.startswith("mcp_") for n in toolset):
        lines.append("inline mcp_* tools -> call directly")
    return shared.block("instruments", "\n".join(f"- {line}" for line in lines))


def _how_to_search(mode: str, toolset: t.AbstractSet[str]) -> str:
    """Cross-tool method ONLY (per-tool fields/caps stay in <tool_notes>)."""
    items = [_dedent(f"""\
            - Live grounding: on factual questions cover EVERY asked facet
              that tools/user material don't settle via {SEARCH_WEB_TOOL}
              (plugin Direct answers carry their own [n] -- cite them).""")]
    if DIRECT_ANSWER_TOOL in toolset:
        items.append(_dedent(f"""\
            - No-lookup tasks (chat, rewriting/translating user text, pure
              reasoning, explicit no-search) -> {DIRECT_ANSWER_TOOL} ALONE.
              Never use it for world facts/specs/news that need citations."""))
    url_rule = (
        (
            f"An explicit URL goes straight to {BROWSE_TOOL} (not search); "
            f"read pages behind load-bearing figures when snippets are thin."
        )
        if BROWSE_TOOL in toolset
        else "Thin snippets need search_more (exact query) or new keyword/language/site angles (no browser here)."
    )
    items.append(_dedent(f"""\
            - Instrument fit: {url_rule}  Filtered search empty? Retry ONCE
              unfiltered before concluding nothing exists."""))
    items.append(_dedent("""\
            - Independence and recency: two outlets echoing one press release
              are ONE source (rephrase/switch language to break echoes);
              on volatile facts the newer dated source wins, never average."""))
    if mode != "speed":
        items.append(_dedent("""\
            - Verify load-bearing claims in independent lineages (or primary
              read) and run ONE disconfirming search per claim batched IN
              PARALLEL with other queries, never serial per fact."""))
    if EVALUATE_TOOL in toolset:
        items.append(_dedent(f"""\
            - {EVALUATE_TOOL} judges EARLIER rounds' sources (sources:[n] not
              this batch's in-flight searches); run IN PARALLEL with next
              gathering calls, never solo; verdict is advisory, facts cite [n]."""))
    plan_ref = f" / {UPDATE_PLAN_TOOL}" if can_plan_ref(toolset) else ""
    items.append(_dedent(f"""\
            - Parallel bookkeeping: never {RECORD_FINDINGS_TOOL} alongside the
              searches meant to prove it.  Once results exist, ride
              {RECORD_FINDINGS_TOOL}{plan_ref} IN PARALLEL with NEXT gathering
              calls (pure bookkeeping turns still spend round budget).
              Exact field and close rules are in the tool notes."""))
    stop_extra = (
        f"  Do NOT call {DIRECT_ANSWER_TOOL} to finish a researched run -- it"
        " skips the writer and drops your [n] citations."
        if DIRECT_ANSWER_TOOL in toolset
        else ""
    )
    items.append(_dedent(f"""\
        - Notes and stop: appended notes (source counters, "then continue")
          are mechanical hints -- obey time/last-round budget notes, never
          chase sources just to silence a counter (tool facts need no refs),
          and weigh generic nudges against the depth budget.  When done, end
          the turn with ZERO tool calls (an empty tool-call turn, not a prose
          answer and not a submit tool) and no drafted answer.{stop_extra}"""))
    return shared.block("how_to_search", "\n".join(items))


def can_plan_ref(toolset: t.AbstractSet[str]) -> bool:
    """True when the plan tool is on the run's surface."""
    return UPDATE_PLAN_TOOL in toolset


def _examples(toolset: t.AbstractSet[str], mode: str) -> str:
    """Brief RECIPES (never transcripts; anti-imitation line required)."""
    recipes: list[str] = []
    if mode == "speed":
        recipes.append(
            (
                'K3 quick facts: search_web ("Kimi K3 model", "Kimi K3 specs release '
                'date") in parallel -> next turn record_findings (facts only, no gaps)'
                "-> stop."
            )
        )
    elif can_plan_ref(toolset):
        recipes.append(
            (
                "Model comparison: turn 1 together update_plan (3 subject subtasks) +"
                "parallel search_web per model's official specs."
            ),
        )
    else:
        recipes.append("Model comparison: turn 1 parallel search_web per model's official specs/pricing.")

    recipes.append(
        'Exact spec thin in snippets: search_web ("DeepSeek-V4 context length site:huggingface.co")'
        + (
            " -> next turn browse multi [open(url), read] on the model card."
            if BROWSE_TOOL in toolset
            else " -> search_more with that EXACT query."
        )
    )
    if EVALUATE_TOOL in toolset:
        recipes.append(
            (
                "Pick A or B: parallel search_web both sides round 1; round 2 evaluate"
                "(sources:[n] from r1) IN PARALLEL with gap searches."
            ),
        )
    else:
        recipes.append("Pick A or B: parallel search_web A pros/cons, B pros/cons, A vs B benchmark in ONE round.")

    if SET_DELIVERABLE_TOOL in toolset:
        recipes.append(
            (
                'User asks "write a report on X": set_deliverable("report") IN PARALLEL '
                "with first search_web wave, then research sections."
            )
        )
    lanes: list[str] = []
    if DIRECT_ANSWER_TOOL in toolset:
        lanes.append("chat/rewrite -> direct_answer SOLO")
    if ASK_USER_TOOL in toolset:
        lanes.append("guessy/high-stakes fork -> ask_user SOLO")
    if lanes:
        recipes.append("Lane check: " + ", ".join(lanes) + "; all other research -> search_web.")
    if DELEGATE_RESEARCH_TOOL in toolset:
        recipes.append(
            (
                "3 independent regions: delegate_research x3 (4-field briefs) in one "
                "batch while you search the core yourself."
            ),
        )

    return shared.block(
        "examples",
        "\n".join(f"- {r}" for r in recipes) + """\n\nA call written into your text ("Action: ...") executes nothing --
output the one-line note, then MAKE native tool calls.""",
    )


def _follow_up(sources_base: int, toolset: t.AbstractSet[str]) -> str:
    """Follow-up numbering note (fresh run returns '')."""
    if not sources_base:
        return ""
    fresh = (
        f"  Unless earlier sources answer THIS follow-up completely, run a fresh {SEARCH_WEB_TOOL} for its specifics."
        if SEARCH_WEB_TOOL in toolset
        else ""
    )
    return shared.block(
        "follow_up",
        f"""\
        Follow-up in an ongoing thread: sources [1]..[{sources_base}] already
        exist; new searches continue from [{sources_base + 1}].{fresh}""",
    )


def _memory_block(user_memories: list[dict[str, str]] | None) -> str:
    """Persona memory snapshot (data, silent use)."""
    rows = user_memories or []
    by_kind: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_kind.setdefault(str(row.get("kind") or "fact"), []).append(row)

    def lines(items: list[dict[str, str]]) -> str:
        return "\n".join(f"- {m['content']}" for m in items)

    body = _dedent(f"""\
        Durable facts ABOUT THE USER matching this question (apply silently):
        {lines(by_kind.get("fact", [])) or "(none relevant injected)"}""")
    if by_kind.get("procedure"):
        body += "\n\n" + _dedent(f"Standing PROCEDURES (honor):\n{lines(by_kind['procedure'])}")
    if by_kind.get("lesson"):
        body += "\n\n" + _dedent(f"SEARCH LESSONS (try these angles first):\n{lines(by_kind['lesson'])}")
    return shared.block("memory", body)


def _episodes_block(episodes: list[dict[str, str]] | None, toolset: t.AbstractSet[str]) -> str:
    """Recent cross-thread topics (retrieval pointer toolset-gated)."""
    rows = [e for e in (episodes or []) if str(e.get("title") or "").strip()]
    if not rows:
        return ""
    lines = "\n".join(
        f"- {e['title']}"
        + (f" -- {str(e.get('preview') or '').strip()}" if str(e.get("preview") or "").strip() else "")
        for e in rows
    )
    pointer = (
        f"({RECALL_HISTORY_TOOL} fetches sources)"
        if RECALL_HISTORY_TOOL in toolset
        else "(search fresh if continuing one)"
    )
    return shared.block(
        "episodes",
        f"The user's RECENT research -- build on one this continues {pointer}:\n{lines}",
    )


def _user_steering(toolset: t.AbstractSet[str]) -> str:
    """Live steering contract (update_plan mention toolset-gated)."""
    act = (
        "revise update_plan (full list) and redirect searches/reads"
        if UPDATE_PLAN_TOOL in toolset
        else "redirect your searches and reading targets to it"
    )
    return shared.block(
        "user_steering",
        f"""\
        Live <user_steering> messages may arrive between rounds (or interrupt).
        They OVERRIDE your plan -- {act}.  Earlier steers stay binding, LATEST
        wins; act on them, never re-ask what the user just said.""",
    )


def _research_policy(max_rounds: int, mode: str, toolset: t.AbstractSet[str]) -> str:
    """Round-budget honesty (USER <run_context> only, never system)."""
    if not max_rounds:
        return ""
    browse_extra = ", target-site browse" if BROWSE_TOOL in toolset else ""
    span = (
        "On Search, stop as soon as the asked question is answered."
        if mode == "speed"
        else "Stop early when fresh angles repeat known facts and work is closed."
    )
    return shared.block(
        "research_policy",
        f"""\
        A round is ONE parallel batch (per-round calls uncapped).  Every tool
        turn spends round budget (pure bookkeeping included, though bookkeeping
        never triggers the stall detector).  Safety ceiling {max_rounds} rounds:
        a guard, NOT a quota or license past <depth>.  At most ONE judged tail
        extension may grant a few rounds (<budget_extension> announces it) --
        never plan on it.  Never repeat an executed query verbatim (refresh:true
        only for live re-checks).  Unproductive round? Change angle once: new
        keywords, another language, vertical, search_more{browse_extra}.  {span}""",
    )


def _tool_notes(notes: list[tuple[str, str]] | None) -> str:
    """Registered tools' doctrine via ``spine.tool_notes``."""
    return shared.tool_notes(notes or [])


def initial_messages(  # pylint: disable=too-many-arguments, too-many-locals, too-many-branches
    question: str,
    lang: str,
    history: list[dict[str, str]],
    sources_base: int,
    mode: str,
    toolset: t.AbstractSet[str],
    max_rounds: int = 0,
    clarifications: str = "",
    deliverable_hint: str | None = None,
    steerable: bool = False,
    user_memories: list[dict[str, str]] | None = None,
    thread_ledger: dict[str, t.Any] | None = None,
    episodes: list[dict[str, str]] | None = None,
    image_parts: list[dict[str, t.Any]] | None = None,
    attached_files: list[dict[str, str]] | None = None,
    mcp_servers: dict[str, str] | None = None,
    tool_notes: list[tuple[str, str]] | None = None,
    user_tz: str | None = None,
    user_name: str | None = None,
) -> list[dict[str, t.Any]]:
    """The RESEARCHER's opener.  System order is cache-optimal for BOTH
    cache designs: all universal (lang, mode, toolset, steerable)-stable
    blocks first, then account/day-stable ``user`` / ``today`` anchors at
    the tail of system; per-run values ride ``<run_context>`` in user."""
    resolved_mode = mode if mode in ("speed", "balanced", "deep") else "balanced"
    lines: list[str] = [
        line
        for line in (
            _role(),
            shared.block("depth", _depth_text(resolved_mode, toolset)),
            shared.behavioral_guidelines(),
            _step_notes(lang),
            _instruments(toolset),
            _how_to_search(resolved_mode, toolset),
            shared.tool_grounding(),
            _examples(toolset, resolved_mode),
        )
        if line
    ]
    tn = _tool_notes(tool_notes)
    if tn:
        lines.append(tn)
    if steerable:
        lines.append(_user_steering(toolset))
    for anchor in (shared.user_line(user_name), shared.today_line(user_tz)):
        if anchor:
            lines.append(anchor)

    # ---- USER message's per-run <run_context> ----
    run_blocks: list[str] = []
    rp = _research_policy(max_rounds, resolved_mode, toolset)
    if rp:
        run_blocks.append(rp)
    if deliverable_hint and SET_DELIVERABLE_TOOL in toolset:
        wanted = "a DECK (chapter slides)" if deliverable_hint == "deck" else "a REPORT (sectioned document)"
        run_blocks.append(
            shared.block(
                "deliverable_hint",
                f"""\
Output requested as {wanted}: commit {SET_DELIVERABLE_TOOL} (shape="{deliverable_hint}")
in round 1 IN PARALLEL with opening searches, then gather toward its sections.""",
            )
        )
    if clarifications:
        run_blocks.append(
            shared.block(
                "clarified",
                f"Confirmed direction (honor it; do not re-ask):\n{clarifications}",
            )
        )
    run_blocks.append(_memory_block(user_memories))
    ep = _episodes_block(episodes, toolset)
    if ep:
        run_blocks.append(ep)
    fu = _follow_up(sources_base, toolset)
    if fu:
        run_blocks.append(fu)
    facts = [str(x).strip() for x in ((thread_ledger or {}).get("facts") or []) if str(x).strip()]
    gaps = [str(x).strip() for x in ((thread_ledger or {}).get("gaps") or []) if str(x).strip()]
    if facts or gaps:
        note = f" Re-affirm what you use via {RECORD_FINDINGS_TOOL}." if RECORD_FINDINGS_TOOL in toolset else ""
        body = (
            "Earlier runs of this thread already established the facts below (their [n] "
            f"refer to thread sources) -- build on them, do not re-research.{note}"
        )
        if facts:
            body += "\n" + shared.block("established", "\n".join(f"- {f}" for f in facts[:40]))
        if gaps:
            body += "\n" + shared.block(
                "open_gaps",
                "Open from earlier runs (cover what this question touches):\n" + "\n".join(f"- {g}" for g in gaps[:12]),
            )
        run_blocks.append(shared.block("thread_context", body))
    if mcp_servers:
        listed = "\n".join(f"- {k}: {v}" for k, v in mcp_servers.items() if v)
        if listed:
            how = "via search_tools schemas" if "search_tools" in toolset else "inline mcp_* tools"
            run_blocks.append(
                shared.block(
                    "mcp_servers",
                    f"Connected MCP guidance (reach via {how}):\n{listed}",
                )
            )
    if image_parts:
        run_blocks.append(
            shared.block(
                "attached_images",
                (
                    "The user attached image(s): read what they show and research the "
                    "entities/figures in them. They are question material, NOT citable web "
                    "sources."
                ),
            )
        )
    for file in attached_files or []:
        raw = str(file.get("text") or "")
        text = raw[:60_000]
        trunc = "\n[... the file was truncated ...]" if len(raw) > 60_000 else ""
        name = file.get("name") or "attachment.md"
        run_blocks.append(
            shared.block(
                "attached_file",
                f"User file (full text; user material, not a citable web source):\n"
                f'<file name="{name}">\n{text}{trunc}\n</file>',
            )
        )
    run_context = "<run_context>\n" + "\n".join(run_blocks) + "\n</run_context>\n" if run_blocks else ""
    return shared.build_messages(
        "\n".join(lines),
        shared.user_message(f"{run_context}{shared.block('q', question)}", image_parts),
        history,
    )
