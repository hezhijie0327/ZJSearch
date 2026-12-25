# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the ``POST /api/v1/runs`` route.

Thin by design (Vane's api.ts, Morphic's app/api/chat/route.ts): parse
and authorize the request, run the pre-flight gates, assemble
:py:func:`agent.loop.run` with its tools / executor / writer, and
encode the timeline ops as NDJSON.  All the mechanics live in the
sibling modules.  After the loop's ``settle``, only two LATE events may
follow -- the related-questions fallback completion and the memory
extraction -- both suppressed on an ``awaiting`` run.  A run that
settles as an error BEFORE any content event becomes the plain-text 502
(prime before streaming, so the status code is honest).
"""

import base64
import json

from searx.zjsearch import apikit
from searx.zjsearch.ai.llm.decision import features as decision_features
from searx.zjsearch.auth import service as auth_service
from searx.zjsearch.ai.prompts.notes import RESUME_NOTE, RESUME_NOTE_WRITE
from searx.zjsearch.ai.prompts.researcher import initial_messages
from searx.zjsearch.ai.runtime.profile import budget, enabled, overview_enabled, SEARCH_MODES
from searx.zjsearch.ai.tasks.search.writer import writer_messages
from searx.zjsearch.ai.api.routes.search_stream import (
    clarify_events,
    drive,
    hosted_response,
    Ndjson,
    respond,
    SettleTail,
)
import logging
import re
import sqlite3
import threading
import time
import typing as t

import flask

from searx.extended_types import sxng_request
from searx.zjsearch.ai.tools import mcp
from searx.zjsearch.ai.tools.browse import read as reader
from searx.zjsearch.ai.browser import config as browser_config
from searx.zjsearch.ai.agent import loop as engine
from searx.zjsearch.ai.agent.fences import parse_fence_json
from searx.zjsearch.ai.llm import config as llm_config
from searx.zjsearch.ai.api import http
from searx.zjsearch.ai.llm import decision, decision_view, jsongate
from searx.zjsearch.ai.llm.accounts import ModelAccount
from searx.zjsearch.ai.llm import sdk as sdk_registry
from searx.zjsearch.ai.tasks.search.context import _relevance_order
from searx.zjsearch.ai.tasks.search.executor import Searches
from searx.zjsearch.ai.tasks.search.state import (
    serialize_subagents,
    state_block,
)
from searx.zjsearch.ai.tasks.report import outline as report_outline
from searx.zjsearch.ai.tools import attachments as uploads
from searx.zjsearch.store.services import uploads as upload_store
from searx.zjsearch.ai.runtime import host as run_host
from searx.zjsearch.ai.runtime import journal as run_journal
from searx.zjsearch.ai.tasks.search.progress import continuation_note, round_progress
from searx.zjsearch.ai.tasks.search.surface import build_tool_surface
from searx.zjsearch.ai.tasks.search.gates import (
    clarify_gate,
    extend_budget_gate,
    research_gate,
    sanitize_questions,
    standalone_question,
)
from searx.zjsearch.ai.tools import (
    ASK_USER_TOOL,
    DIRECT_ANSWER_TOOL,
    display_item,
    parse_direct_answer_call,
)
from searx.zjsearch.ai.tools import memory as memory_cap

logger = logging.getLogger(__name__)

_URL_RE = re.compile(r"https?://[^\s<>\"']+")


def _ask_shape(arguments: str) -> dict[str, t.Any] | None:
    """The mid-run ``ask_user`` tool arguments -> the ask event's payload
    (the same sanitized shape the clarify gate emits); ``None`` when the
    model asked an unusable question."""
    value = jsongate.json_object_of(arguments) or {}
    questions = sanitize_questions(value.get("questions"))
    if not questions:
        return None
    return {
        "intro": str(value.get("intro") or "").strip()[:200],
        "questions": questions,
    }


def _budget_extension_tail(
    cfg: dict[str, t.Any],
    question: str,
    state: t.Any,
    base_rounds: int,
    account: t.Any,
) -> t.Callable[[int], tuple[int, str]]:
    """The loop's budget-tail callback factory: ONE judged extension (the
    gate reads the ledger's live state), the grant clamped to a fraction
    of the base budget -- a tail-lights top-up, never a doubling."""

    def tail(executed_rounds: int) -> tuple[int, str]:
        extra, reason = extend_budget_gate(cfg, question, executed_rounds, state.facts, state.gaps, account=account)
        return min(max(extra, 0), max(2, base_rounds // 6)), reason

    return tail


def _direct_shape(call: dict[str, t.Any]) -> str | None:
    """The loop's DIRECT-answer hook: the submitted answer when the call
    is ``direct_answer`` carrying one, ``None`` for any other call (the
    loop then runs the turn as an ordinary one)."""
    if str(call.get("name") or "") != DIRECT_ANSWER_TOOL:
        return None
    return parse_direct_answer_call(call)


_LANE_FINAL_WAIT_SECONDS = 120.0
"""The write boundary's bounded wait for backgrounded subagent lanes -- 
past it the run settles honestly (their digests already in the feed are
written, undelivered <task_result> injections are dropped)."""


def _late_feed(
    state: Searches,
) -> t.Callable[[bool], tuple[list[dict[str, t.Any]], list[dict[str, t.Any]]]]:
    """The loop's background-lane drain: on the FINAL call (the write
    boundary) it first gives the lanes their bounded wait, then flushes
    the remaining events + queued digests."""

    def feed(final: bool) -> tuple[list[dict[str, t.Any]], list[dict[str, t.Any]]]:
        if final:
            state.wait_for_lanes(_LANE_FINAL_WAIT_SECONDS)
        return state.drain_late()

    return feed


_RESUME_MAX_CHARS = 2_000_000
"""The replayed conversation's JSON budget (a deep run's transcript with
hundreds of sources lands well under it; a bigger payload is a corrupt
store -- fresh-conversation fallback, not a 413)."""


def parse_resume(raw: t.Any, sources_base: int) -> dict[str, t.Any] | None:
    """The CONTINUE contract's replay payload: the client sends a dead
    attempt's exact conversation back (the ``ctx`` checkpoints the server
    store persisted).  Returns ``None`` for an absent or malformed
    payload (the caller silently builds a fresh conversation instead);
    assistant ``thinking`` blocks are STRIPPED -- their signatures never
    survive a process border, and the transcript's text and tool turns
    carry everything the continuation needs."""
    if not isinstance(raw, dict):
        return None
    raw_messages = raw.get("messages")
    if not isinstance(raw_messages, list) or not raw_messages:
        return None
    messages: list[dict[str, t.Any]] = []
    for raw_message in raw_messages[:400]:
        if not isinstance(raw_message, dict) or not str(raw_message.get("role") or ""):
            return None
        message = dict(raw_message)
        content = message.get("content")
        if isinstance(content, list):
            message["content"] = [
                block for block in content if not (isinstance(block, dict) and block.get("type") == "thinking")
            ]
        messages.append(message)
    try:
        if len(json.dumps(messages, ensure_ascii=False)) > _RESUME_MAX_CHARS:
            return None
    except (TypeError, ValueError):
        return None

    def _clamped(key: str, ceiling: int) -> int:
        try:
            return min(abs(int(raw.get(key))), ceiling)
        except (TypeError, ValueError):
            return 0

    sources: list[dict[str, t.Any]] = []
    raw_sources = raw.get("sources")
    if isinstance(raw_sources, list):
        for item in raw_sources[:2000]:
            if not isinstance(item, dict):
                continue
            n = int(item.get("n") or 0)
            url = str(item.get("url") or "").strip()
            if n < 1 or n > sources_base or not url:
                continue
            sources.append({"n": n, "url": url[:500], "title": str(item.get("title") or "")[:300]})
    # the archived SUBAGENT registry (C1): the handles' identities,
    # briefs, conversations and ledgers -- the follow-up channel survives
    # a process border.  Each entry re-validates shallowly (shape only;
    # deep content is the model's own transcript).
    subagents: dict[str, t.Any] = {}
    raw_subagents = raw.get("subagents")
    if isinstance(raw_subagents, dict):
        for key, item in raw_subagents.items():
            if key == "dropped" or not isinstance(item, dict):
                continue
            if not (str(key).startswith("S") and len(key) <= 8 and isinstance(item.get("messages"), list)):
                continue
            archived_messages = [
                dict(m) for m in item["messages"][:400] if isinstance(m, dict) and str(m.get("role") or "")
            ]
            if not archived_messages:
                continue
            subagents[str(key)] = {
                "seq": item.get("seq") if isinstance(item.get("seq"), int) else 0,
                "followups": (item.get("followups") if isinstance(item.get("followups"), int) else 0),
                "parsed": (item.get("parsed") if isinstance(item.get("parsed"), dict) else {}),
                "messages": archived_messages,
                "facts": (item.get("facts") if isinstance(item.get("facts"), list) else []),
                "gaps": item.get("gaps") if isinstance(item.get("gaps"), list) else [],
            }
    return {
        "messages": messages,
        "sources": sources,
        "subagents": subagents,
        "entry_base": _clamped("entry_base", 100_000),
        "round_base": _clamped("round_base", 1000),
        # the interrupted REPORT's stored outline (best-effort -- the
        # client's snapshot is lossy, key_questions regenerate empty; the
        # TOC the user already saw stays stable, which is the point)
        "outline": raw.get("outline") if isinstance(raw.get("outline"), dict) else None,
        # the run died INSIDE the writer (the client marks it): the resume
        # note swaps to write-direct -- no new gathering, straight back
        # into the write with the transcript's material
        "write_direct": bool(raw.get("write_direct")),
    }


def _resolve_uploads(raw: t.Any) -> list[t.Any]:
    """The composer uploads at PICK time and the run carries IDs: resolve
    them into the inline attachment shape ``parse_uploads`` reads (an image
    becomes its data URL HERE -- the browser never shipped the bytes
    twice).  Unknown / expired ids are dropped, like every other bad
    attachment."""
    if not isinstance(raw, list):
        return []
    out: list[t.Any] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        upload_id = str(item.get("id") or "").strip()
        if not upload_id:
            out.append(item)  # an inline entry (an older client) passes through
            continue
        found = upload_store.load(upload_id)
        if not found:
            continue
        if found["kind"] == "image":
            out.append(
                {
                    "kind": "image",
                    "mime": found["mime"],
                    "name": found["name"],
                    "data": "data:" + found["mime"] + ";base64," + base64.b64encode(found["raw"]).decode("ascii"),
                }
            )
        else:
            out.append(
                {
                    "kind": "file",
                    "mime": "text/markdown",
                    "name": found["name"],
                    "data": found["raw"].decode("utf-8", "replace"),
                }
            )
    return out


def _search(  # pylint: disable=too-many-branches, too-many-statements, too-many-locals
    degraded: bool = False,
) -> flask.Response:
    """AI Search: the researcher/writer split on the shared agent loop."""
    cfg = llm_config.llm_cfg()
    payload, q, _ctx = http.authorize(gate=enabled() and llm_config.configured(cfg))
    started_at = time.time() * 1000.0
    # the client-owned thread identity (browser-stored conversation): logged
    # for problem localization; the STORE it projects into is the server's
    thread = str(payload.get("thread") or "").strip()[:64]
    if thread:
        logger.info("zjsearch_ask_search: thread %s", thread)
    try:
        run_no = int(payload.get("run_no") or 0)
    except (TypeError, ValueError):
        run_no = 0
    if run_no <= 0 and thread:
        # the AI Overview card posts a thread but no ordinal (its store
        # record is always run 1); every other host sends it explicitly
        run_no = 1
    # THE OVERVIEW TIER: the classic results page's AI Overview -- the
    # page's own results ride in as the seeded source registry AND as the
    # researcher's first-turn <sources> context; the tool surface drops
    # search_web (runs/search/surface.py's overview branch).  The gate is
    # the overview feature's own flag, not ai_search's.
    overview = str(payload.get("mode") or "").strip().lower() == "overview"
    overview_ctx = ""
    overview_sources: list[dict[str, t.Any]] = []
    if overview:
        if not overview_enabled():
            apikit.api_error(404, "AI overview is not enabled")
        overview_ctx = str(payload.get("context") or "").strip()
        if not overview_ctx:
            apikit.api_error(422, "overview context is required")
        raw_seeds = payload.get("sources")
        if isinstance(raw_seeds, list):
            # every numbered lane of the context feed (results, the infobox,
            # direct answers, recalled pages -- up to 26 entries), with the
            # card fields and the snippet body the store indexes; URL-less
            # lanes carry kind ("answer" / "infobox") like researched runs
            for item in raw_seeds[:32]:
                if not isinstance(item, dict):
                    continue
                kind = item.get("kind") if item.get("kind") in ("answer", "infobox") else None
                url = str(item.get("url") or "")[:500]
                if not url and kind is None:
                    continue
                try:
                    seed_n = int(item.get("n"))
                except (TypeError, ValueError):
                    seed_n = 0
                if seed_n <= 0:
                    continue
                seed: dict[str, t.Any] = {
                    "n": seed_n,
                    "url": url,
                    "title": str(item.get("title") or "")[:200],
                    "netloc": str(item.get("netloc") or "")[:200],
                    "favicon": str(item.get("favicon") or "")[:500],
                    "content": str(item.get("content") or "")[:2000],
                }
                if kind is not None:
                    seed["kind"] = kind
                if isinstance(item.get("slot"), int) and not isinstance(item.get("slot"), bool):
                    seed["slot"] = int(item["slot"])
                if isinstance(item.get("engines"), list):
                    seed["engines"] = [str(engine) for engine in item["engines"][:4] if str(engine).strip()]
                if item.get("history") is True:
                    seed["history"] = True
                overview_sources.append(seed)
    # follow-up thread: prior Q&A turns + the global [n] numbering base
    raw_history = payload.get("history")
    history: list[dict[str, str]] = []
    if isinstance(raw_history, list):
        for item in raw_history[:4]:
            if isinstance(item, dict) and item.get("q") and item.get("a"):
                history.append({"q": str(item["q"])[:300], "a": str(item["a"])[:2000]})
    try:
        # the [n] base is the thread's GLOBAL counter -- a heavy deep run
        # gathers hundreds of sources, the old 200 clamp made a continue's
        # fresh mints collide with the dead attempt's numbers
        sources_base = min(abs(int(payload.get("sources_base"))), 2000)
    except (TypeError, ValueError):
        sources_base = 0
    # the CONTINUE replay: the client sends a dead attempt's exact
    # conversation back (the ctx checkpoints) -- the resumed run continues
    # THE conversation instead of restarting the research.  ``None`` (an
    # old client, a corrupt store) silently falls back to the fresh path.
    resume = parse_resume(payload.get("resume"), sources_base)
    if resume is not None:
        logger.info(
            "zjsearch_ask_search: resuming a dead run's conversation (%d messages, entry_base=%d, round_base=%d)",
            len(resume["messages"]),
            resume["entry_base"],
            resume["round_base"],
        )
    # THE SERVER-RUN KNOWLEDGE CONTEXT: the AI Search host opts in with
    # `live_recall`; the route then assembles the run's pre-flight material
    # from the store -- the user's active memories and site notes, the
    # recent episodes, the uploaded file heads and the past-source/topic
    # lanes.  No browser-side corpus, no recall payload fields.
    live_recall = bool(payload.get("live_recall"))
    user_memories: list[dict[str, str]] = []
    site_notes: list[dict[str, str]] = []
    episodes: list[dict[str, str]] = []
    recall_entries: list[dict[str, str]] = []
    past_sources: list[dict[str, str]] = []
    prior_topics: list[str] = []
    if live_recall:
        try:
            from searx.zjsearch.store import config as store_config  # pylint: disable=import-outside-toplevel
            from searx.zjsearch.store.services import reads as store_reads  # pylint: disable=import-outside-toplevel

            live_recall = store_config.configured()
            if live_recall:
                memory_rows = store_reads.list_memories(200)
                user_memories = [
                    {"id": str(row["id"]), "kind": str(row["kind"]), "content": str(row["content"])}
                    for row in memory_rows
                    if str(row.get("state")) == "active" and not row.get("host")
                ]
                site_notes = [
                    {
                        "id": str(row["id"]),
                        "kind": str(row["kind"]),
                        "host": str(row["host"]),
                        "content": str(row["content"]),
                    }
                    for row in memory_rows
                    if str(row.get("state")) == "active" and row.get("host")
                ][:8]
                episodes = [
                    {
                        "id": str(row["id"])[:64],
                        "title": str(row["title"])[:80],
                        "preview": str(row["preview"])[:120],
                    }
                    for row in store_reads.episodes(q, 6)
                    if str(row.get("title") or "").strip()
                ]
                past = store_reads.past_context(q)
                past_sources = past["sources"][:6]
                prior_topics = past["topics"][:8]
                recall_entries = [
                    {"url": "", "title": str(file["title"]), "text": str(file["text"])} for file in past["files"]
                ]
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch ai search: the store pre-context failed", exc_info=True)
            live_recall = False
            user_memories, site_notes, episodes, recall_entries, past_sources, prior_topics = [], [], [], [], [], []
    raw_attachments = _resolve_uploads(payload.get("attachments"))
    image_parts, attached_files = ([], []) if degraded else uploads.parse_uploads(raw_attachments)
    # the conversion receipt: the client shipped BYTES, only the server's
    # converter can read PDFs/Office documents -- the extracted markdown
    # rides as a STORAGE-ONLY event the run projection files as a document
    # row (searchable, embeddable, recallable) instead of just the
    # attachment table's opaque bytes.  Emitted on EVERY path
    # (the clarify gate and the no-research write included -- the file is
    # the user's material whatever the run shape).
    attachment_event = (
        {
            "e": "attachment",
            "items": [
                {
                    "name": str(f.get("name") or "attachment"),
                    "mime": "text/markdown",
                    "text": str(f.get("text") or ""),
                }
                for f in attached_files
            ],
        }
        if attached_files
        else None
    )
    # the clarify gates are TEXT-only completions -- without this note they
    # answer "no image came through" about an image the researcher WILL see
    gate_note = (
        "\n(The user has attached image(s) to this question; the research" " agent can see them.)"
        if image_parts
        else ""
    )
    mode = str(payload.get("mode") or "balanced").strip().lower()
    if mode != "overview" and mode not in SEARCH_MODES:
        mode = "balanced"
    lang = http.answer_lang(payload)

    raw_search_language = str(payload.get("search_language") or "").strip()
    if raw_search_language.lower() in ("", "auto", "all"):
        raw_search_language = ""
    # the clarify round-trip: "ask" = the gate may fire (first run of a
    # gated mode), "answered"/"skipped" = the user responded -- the run
    # then researches with the confirmed direction (or without one)
    clarify_state = str(payload.get("clarify_state") or "ask").strip().lower()
    if clarify_state not in ("ask", "answered", "skipped"):
        clarify_state = "ask"
    clarifications = str(payload.get("clarifications") or "").strip()[:2000]
    if resume is not None:
        # a resume re-enters a conversation that already passed every
        # gate: no clarify (the direction is in the transcript), and the
        # research phase is the POINT of the call
        clarify_state = "answered"
        clarifications = ""
    if mode == "overview" and clarify_state == "ask":
        # the overview card auto-answers on the results page -- nobody is
        # watching a clarify card there; the tier skips the gate entirely
        clarify_state = "skipped"
    # the REPORT shape: an outline-driven, per-section document -- EVERY
    # mode serves it now (the write-boundary flip lane resolved the old
    # balanced/deep gate; a speed run's flipped document is honestly thin
    # because its corpus is), always subject to the outline gate (a
    # malformed skeleton falls back to the single-write answer shape
    # below)
    report_requested = bool(payload.get("report"))
    # the DECK shape: the SAME outline-driven machinery on the SLIDE output
    # contract (the synthesizer takes the deck flag) -- mutually exclusive
    # with the report flag, the established shape wins the ambiguity
    deck_requested = bool(payload.get("deck")) and not report_requested
    # THE STORE PROJECTION: the run's server-side shadow (start row, event
    # log, archives, memories, ctx checkpoints, the terminal settle).  It
    # opens HERE, before every gate, so even a clarify-gate / failed run
    # lands in the library whether or not the browser comes back.
    store_mode = "deck" if deck_requested else ("report" if report_requested else mode)
    projection = None
    if thread:
        try:
            from searx.zjsearch.store.pipeline import (
                projection as store_projection,
            )  # pylint: disable=import-outside-toplevel

            projection = store_projection.open_projection(
                thread,
                run_no,
                q,
                store_mode,
                started_at,
                attachments=raw_attachments if isinstance(raw_attachments, list) else None,
                seed_sources=overview_sources if overview else None,
                clarify=clarifications if clarify_state == "answered" and resume is None else "",
                clarify_state=clarify_state if resume is None else "",
                resumed=resume is not None,
            )
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch ai search: the store projection failed to open", exc_info=True)
    # everything outline-driven downstream (template parsing, the
    # continue-restore, the gates, the synthesizer injection) reads the
    # union; only the PROMPTS care which shape it is
    outline_requested = report_requested or deck_requested
    max_rounds = budget("max_rounds", mode, 2)
    # the delegation gate's rung: 0 unless the depth probe graded the
    # question -- subagents are the HEAVY question's tool (rung >= 3) and
    # never fire without the effort grader
    depth_rung = 0
    # the pre-flight gate (Vane's skipSearch, narrowed to our contract): a
    # question carrying a URL always researches (the page read IS the
    # research); everything else passes one small completion that skips
    # research only for greetings, chat and writing tasks -- a CONTINUE
    # always researches (the transcript IS the research, no gate spend)
    account = ModelAccount()
    research_needed = resume is not None or (
        mode != "overview" and (bool(_URL_RE.search(q)) or research_gate(cfg, q, account=account))
    )
    # the clarify PRE-GATE (fail-open): two decision nouls decide whether
    # the query even reaches the (expensive) clarify completion -- AMBIGUOUS
    # (the answer's key depends on unstated intent) or HIGH-STAKES (a
    # forecasting/investment/purchase/health/legal direction).  They are
    # separate questions ON PURPOSE: "which index fund should I buy" reads
    # perfectly clear and still must not run on a guess -- one bundled
    # noul let clear-but-risky queries through.  The gate itself stays as
    # the second opinion for everything ambiguous enough to reach it; the
    # pre-screen's verdict + spend join the Decisions card either way.
    clarify_worth_asking = True
    pre_entry: dict[str, t.Any] | None = None
    if research_needed and clarify_state == "ask" and not history:
        pre = decision_features("clarify_gate")
        if pre.get("enabled") and decision.available():
            try:
                started = time.monotonic()
                pre_out = decision.evaluate(
                    q,
                    {
                        "ambiguous": {
                            "type": "noul",
                            "instructions": "Is this question genuinely ambiguous (the answer's key depends on unstated user intent/scope/criteria, and guessing wrong wastes the whole research)?",
                        },
                        "high_stakes": {
                            "type": "noul",
                            "instructions": 'Is this a high-stakes question (forecast, investment, purchase, health, legal) whose assumptions change the answer?',
                        },
                    },
                    timeout=5.0,
                    account=account,
                )
                answers = pre_out.get("answers") if isinstance(pre_out, dict) else None
                ambiguous = answers.get("ambiguous") if isinstance(answers, dict) else None
                stakes = answers.get("high_stakes") if isinstance(answers, dict) else None
                ambiguous_min = float(pre.get("ambiguous_min", 0.65))
                high_stakes_min = float(pre.get("high_stakes_min", 0.60))
                ambiguity = float(ambiguous.get("noul") or 0.0) if isinstance(ambiguous, dict) else 0.0
                stakes_score = float(stakes.get("noul") or 0.0) if isinstance(stakes, dict) else 0.0
                if isinstance(ambiguous, dict) or isinstance(stakes, dict):
                    worth = ambiguity >= ambiguous_min
                    clarify_worth_asking = worth or stakes_score >= high_stakes_min
                if isinstance(answers, dict) and answers:
                    pre_entry = {
                        "id": decision_view.stable_decision_id("clarify_gate", {"q": q[:200], "answers": answers}),
                        "purpose": "clarify_gate",
                        "question": "Per question: ambiguous (intent-dependent) / high_stakes (forecast/investment/health/legal) -- noul 0-1, either above its threshold opens the clarify round-trip",
                        "target": q[:200],
                        "answers": answers,
                        "record_questions": [
                            {
                                "name": "ambiguous",
                                "instructions": "The query reads intent-ambiguous",
                            },
                            {
                                "name": "high_stakes",
                                "instructions": "The query is a high-stakes direction",
                            },
                        ],
                        "view": decision_view.build_decision_view(
                            [
                                decision_view.noul_view_item(
                                    "ambiguous",
                                    "The query reads intent-ambiguous",
                                    value=ambiguity,
                                    threshold=ambiguous_min,
                                    polarity="against",
                                    status="warn" if ambiguity >= ambiguous_min else "pass",
                                ),
                                decision_view.noul_view_item(
                                    "high_stakes",
                                    "The query is a high-stakes direction",
                                    value=stakes_score,
                                    threshold=high_stakes_min,
                                    polarity="against",
                                    status="warn" if stakes_score >= high_stakes_min else "pass",
                                ),
                            ]
                        ),
                        "worth_asking": clarify_worth_asking,
                        "ms": int((time.monotonic() - started) * 1000),
                    }
            except Exception:  # pylint: disable=broad-except
                clarify_worth_asking = True
    if research_needed and clarify_worth_asking and clarify_state == "ask" and not history:
        gate = clarify_gate(cfg, q, lang, account=account, attachments_note=gate_note)
        if gate:
            gate_preamble = ([{"e": "decisions", "items": [pre_entry]}] if pre_entry else []) + (
                [attachment_event] if attachment_event else []
            )
            stream = Ndjson(
                clarify_events(gate),
                cfg,
                q,
                lang,
                account=account,
                judgments=[pre_entry] if pre_entry else None,
                preamble=gate_preamble or None,
                projection=projection,
            )
            return respond(stream)
    # the interactive browser session (its read included) rides when the
    # built-in engine is ready (zjsearch.browser): the reader lane, the
    # login/interaction escape hatch -- one tool surface
    browser_on = browser_config.ready()
    # the USER'S IANA timezone (the browser's Intl API): "today" is the
    # user's today -- every <today> block anchors to it; unknown/absent
    # values degrade to the server's local clock (spine labels it)
    user_tz = str(payload.get("timezone") or "").strip()[:64] or None
    # the USER'S display name, resolved SERVER-SIDE from the bound
    # account (the <user> anchor beside <today>/<answer_language>) --
    # captured on the request thread like images_proxied below (the
    # driver thread carries no request context); '' outside oidc mode
    user_name = auth_service.resolve_display()
    # the MCP bridge (zjsearch.mcp) assembles with the toolset below:
    # the search_tools discovery index covers the MCP servers' tools
    if not research_needed:
        # the no-research run: the writer alone -- the zero-tool case of the
        # shared loop (one streamed write turn whose prose IS the answer).
        # THE RECALL FALLBACK: the client's pre-run recall may have surfaced
        # the user's OWN uploaded files (url-less file entries) -- a
        # write-classified question that actually points at them ("find X
        # in my framework files" misread as writing) still reaches the
        # material:
        # the recalled heads ride the writer's <attached_file> channel,
        # the same block a real request attachment uses.  Request
        # attachments win when present (no mixing of the two channels).
        recalled_files = (
            [
                {"name": entry["title"], "text": entry["text"]}
                for entry in recall_entries
                if not entry["url"] and entry["text"]
            ]
            if recall_entries
            else []
        )
        writer_files = attached_files or (recalled_files or None)
        # THE OVERVIEW TIER's feed: the page context's [n] lines are the
        # whole corpus -- the writer cites them positionally, exactly like
        # a researched run's feed, and the shape ladder's overview rung
        # sizes the answer
        overview_feed = [line for line in overview_ctx.split("\n") if line.strip()] if mode == "overview" else []
        events = engine.run(
            cfg,
            writer_messages(
                q,
                lang,
                history,
                overview_feed,
                mode,
                None,
                False,
                sources_base,
                # the overview tier rides the CITED contract (its [n] feed
                # is the whole corpus, the shape ladder's overview rung
                # sizes the answer); only the greeting/chat write stays
                # direct -- direct=True drops the context and bans [n]
                direct=mode != "overview",
                image_parts=image_parts or None,
                attached_files=writer_files,
                tz=user_tz,
                user_name=user_name,
            ),
        )
        # THE OVERVIEW'S SOURCES WIRE EVENT: the zero-tool write loop emits
        # no `sources` of its own, and every stored-run surface (thread page,
        # share replay, inspector) rebuilds run.sources from run_events --
        # without this event a stored overview replayed with [n] citations
        # and ZERO sources.  Preamble runs through projection.feed (writes
        # run_events AND folds into self.sources) and yields to the client;
        # prime() still pulls self.events directly so 502 stays honest.
        preamble: list[dict[str, t.Any]] = (
            [{"e": "sources", "items": overview_sources}] if mode == "overview" and overview_sources else []
        )
        if attachment_event:
            preamble.append(attachment_event)
        stream = Ndjson(
            events,
            cfg,
            q,
            lang,
            account=account,
            preamble=preamble or None,
            clarifications=clarifications,
            projection=projection,
        )
        response = respond(stream)
        if response.status_code == 502 and image_parts and not degraded:
            if projection is not None:
                projection.abandon()
            logger.warning("zjsearch_ask_search: multimodal request rejected -- retrying text-only")
            return _search(degraded=True)
        return response

    research_q = (standalone_question(cfg, q, history, lang, account=account) if history else "") or q
    depth_probe_entry: dict[str, t.Any] | None = None
    # the DEPTH PROBE: the decision model grades how deep/broad the
    # question needs to be (one score call) and the mode's round LADDER
    # scales accordingly -- the model-controlled depth made literal (the
    # budget number is only the top rung; fail-open keeps the default)
    probe = decision_features("depth_probe")
    # the code-side LADDER FALLBACK: the deployment may tune the ladder
    # per mode, but the model-judged sizing must not silently depend on
    # it -- without settings these defaults keep both directions of the
    # budget alive (a trivial question on deep still lands on a small
    # rung, an exhaustive one still earns the top)
    _LADDER_DEFAULTS = {
        "balanced": [12, 24, 36, 48, 60],
        "deep": [15, 35, 60, 90, 120],
    }
    if probe.get("enabled") and mode in ("speed", "balanced", "deep") and decision.available():
        try:
            started = time.monotonic()
            depth_question: dict[str, t.Any] = {
                "type": "score",
                "instructions": 'How deep and broad does the research for this question need to be (0 = a quick lookup, 4 = an exhaustive multi-facet investigation)?',
                "criteria": [
                    "A quick lookup: one or two searches settle it, or a built-in tool (calendar, clock, calculate) answers it outright",
                    "A facet overview: a handful of searches",
                    "Multi-facet research: definitions, mechanics, context",
                    "A full research project: cross-verification, multiple angles, page reads",
                    "An exhaustive investigation: many facets, comparisons, recent dynamics",
                ],
            }
            out = decision.evaluate(
                (research_q if research_q else q) + gate_note,
                {"depth": depth_question},
                timeout=8.0,
                account=account,
            )
            answers = out.get("answers") if isinstance(out, dict) else None
            depth = answers.get("depth") if isinstance(answers, dict) else None
            if isinstance(depth, dict) and depth.get("score") is not None:
                rung = max(0, min(int(round(float(depth["score"]))), 4))
                depth_rung = rung
                legend = depth.get("legend") if isinstance(depth.get("legend"), dict) else None
                probabilities = depth.get("probabilities") if isinstance(depth.get("probabilities"), dict) else None
                confidence = depth.get("confidence")
                depth_probe_entry = {
                    "id": decision_view.stable_decision_id("depth_probe", {"q": (research_q or q)[:200], "rung": rung}),
                    "purpose": "depth_probe",
                    "question": "How deep and broad does the research need to be (score 0-4)?",
                    "target": (research_q or q)[:200],
                    "answer": depth,
                    "view": decision_view.build_decision_view(
                        [
                            decision_view.score_view_item(
                                "depth",
                                str(depth_question["instructions"]),
                                value=rung,
                                scale_max=decision_view.score_scale_max(depth, depth_question),
                                legend=legend,
                                probabilities=probabilities,
                                confidence=float(confidence) if isinstance(confidence, (int, float)) else None,
                            )
                        ]
                    ),
                    "ms": int((time.monotonic() - started) * 1000),
                }
                # the round LADDER scales WITHIN the tier; speed keeps its
                # one-round policy (its budget is the runaway guard only)
                ladder = [int(x) for x in (probe.get(f"ladder_{mode}") or [])] or _LADDER_DEFAULTS.get(mode, [])
                if ladder:
                    max_rounds = ladder[min(rung, len(ladder) - 1)]
        except Exception:  # pylint: disable=broad-except
            pass
    # TIER AUTO-SIZING: the probe's extreme grades move the run ONE step
    # across the product ladder.  Down: a quick lookup (0) on the default
    # tier is the speed product's job (one round, no plan machinery,
    # compact answer).  Up: a research-project grade (3+) earns one step
    # up (speed -> balanced -> deep -- the delegation tools and the
    # THOROUGH writer budget are the full project's).  Middle grades keep
    # the chosen tier; deep is the ceiling and never moves.  An explicit
    # deliverable (report/deck) is never a lookup, so it skips the
    # downgrade but earns the upgrade; a CONTINUE never switches product
    # mid-thread; a failed probe keeps the chosen tier (fail-open).  The
    # verdict rides the probe's Decisions row so the move is visible.
    if depth_probe_entry and resume is None:
        if mode == "balanced" and depth_rung == 0 and not outline_requested:
            mode = "speed"
            max_rounds = budget("max_rounds", mode, 2)
            depth_probe_entry["downgrade"] = mode
        elif mode in ("speed", "balanced") and depth_rung >= 3:
            mode = "balanced" if mode == "speed" else "deep"
            ladder = [int(x) for x in (probe.get(f"ladder_{mode}") or [])] or _LADDER_DEFAULTS[mode]
            max_rounds = ladder[min(depth_rung, len(ladder) - 1)]
            depth_probe_entry["upgrade"] = mode
    outline: dict[str, t.Any] | None = None
    # the output TEMPLATE rides the request body (presets AND user-defined
    # ones): a valid template switches the outline gate from free
    # generation to FIXED-structure adaptation
    report_template = report_outline.parse_template(payload.get("template")) if outline_requested else None
    if outline_requested and payload.get("template") is not None and report_template is None:
        logger.info("zjsearch_ask_search: malformed report template -- falling back to the free outline")
    outline_attachments = [
        {"name": str(f.get("name") or "attachment"), "text": str(f.get("text") or "")} for f in (attached_files or [])
    ]
    # the outline gate's topic screen: `prior_topics` came from the store's
    # pre-flight recall above (titles only -- the researcher's feed never
    # sees recalled content)
    if outline_requested and resume is not None and resume.get("outline"):
        # THE CONTINUE's outline restoration: the interrupted report's
        # stored skeleton re-validated -- a fresh gate completion would
        # mint a DIFFERENT TOC mid-thread (the outline event replaces the
        # stored one client-side); a malformed restore falls through to
        # the gates below
        restored = report_outline.restored_outline(resume["outline"], research_q)
        if restored is not None:
            outline = restored
            logger.info(
                "zjsearch_ask_search: restored the interrupted report's outline (%d sections)",
                len(restored["sections"]),
            )
    outline_started: float | None = None
    if outline_requested and outline is None:
        outline_started = time.monotonic()
        if report_template is not None:
            outline = report_outline.build_outline_from_template(
                cfg,
                research_q,
                lang,
                clarifications if clarify_state == "answered" else "",
                report_template,
                account=account,
                attachments=outline_attachments,
                deck=deck_requested,
                tz=user_tz,
            )
        else:
            outline = report_outline.build_outline(
                cfg,
                research_q,
                lang,
                clarifications if clarify_state == "answered" else "",
                account=account,
                attachments=outline_attachments,
                prior_topics=prior_topics,
                deck=deck_requested,
                tz=user_tz,
            )
        if outline is None:
            logger.info("zjsearch_ask_search: outline gate failed -- falling back to the single write")
    # the image-proxy preference, read ON the request thread: the run
    # executes on the run host's driver thread and the writer coroutine
    # bridges onto the shared network loop -- NEITHER carries a flask
    # request context, so sxng_request raises "Working outside of request
    # context" the moment the write turn builds (the searches survive the
    # same detour only because gather clones a context per worker from
    # the state's template)
    images_proxied = bool(sxng_request.preferences.get_value("image_proxy"))
    # the run's availability gates: the tool surface assembly (below)
    # and the searches state read them -- the browser engine and a
    # live recall.  The evaluate tool needs NO gate: it rides the
    # chat fallback (llm.decision.judge_via_chat) when the decision
    # model is absent, so it registers on every research tier.
    recall_on = bool(recall_entries or live_recall)
    state = Searches(
        sxng_request.preferences,
        list(sxng_request.user_plugins),
        sources_base,
        search_language=raw_search_language,
        max_rounds=max_rounds,
        user_memories=user_memories,
        site_notes=site_notes,
        recall_entries=recall_entries,
        live_recall=live_recall,
        lang=lang,
        cfg=cfg,
        account=account,
        tz=user_tz,
    )
    state.question_held = research_q
    # THE DELIVERABLE FLIP's route-side stash: the outline gate's context
    # travels on the state so the set_deliverable handler can mint a flip
    # skeleton with the same inputs the route-time gate used (the flip
    # lane reads back through state.take_flip_deliverable at the boundary)
    state.route_outline = outline
    state.clarified_direction = clarifications if clarify_state == "answered" else ""
    state.prior_topics = prior_topics
    if outline:
        # the outline's deliverable-entity screen: entities no section
        # researches become the researcher's <deliverable_entities> block
        # and plan_review's plan_complete question
        state.deliverable_entities = report_outline.uncovered_entities(outline)
        outline_title = str(outline["title"])
        outline_entry = {
            "id": decision_view.stable_decision_id("outline", outline_title),
            "purpose": "outline",
            "question": "The report skeleton: sections and the deliverable entities they cover",
            "target": outline_title[:120],
            "sections": len(outline["sections"]),
            "entities": len(outline.get("entities") or []),
            "uncovered": len(state.deliverable_entities),
            "ms": int((time.monotonic() - outline_started) * 1000) if outline_started is not None else 0,
        }
    else:
        outline_entry = None
    # the PRE-FLIGHT verdicts surface BEFORE the loop's first event (the
    # Decisions card opens with them): the clarify pre-screen, the depth
    # probe and the outline gate -- each already judged while the client
    # watched the boot skeleton
    preflight = [entry for entry in (pre_entry, depth_probe_entry, outline_entry) if entry]
    if depth_probe_entry:
        state.judgments.append(depth_probe_entry)
    past_ref: list[dict[str, t.Any]] = []

    # the single write's document cells: the boundary's shape resolution
    # lands here -- the loop calls the resolver BEFORE the writer builds,
    # so ``write()`` reads a settled structure and ``write_intro`` yields
    # the outline's announce at the position the old synthesizer's first
    # snapshot occupied
    write_structure: list[dict[str, t.Any] | None] = []
    write_intro_events: list[dict[str, t.Any]] = []

    def _outline_announce(o: dict[str, t.Any], deck: bool) -> dict[str, t.Any]:
        snap: dict[str, t.Any] = {
            "e": "outline",
            "title": o["title"],
            "subtitle": o["subtitle"],
            "sections": [{**s, "status": "pending"} for s in o["sections"]],
        }
        name = str(o.get("template") or "").strip()
        if name:
            snap["template"] = name
        if deck:
            snap["shape"] = "deck"
        return snap

    def synthesizer(tally: t.Any) -> t.Iterator[dict[str, t.Any]] | None:
        """The write boundary's SHAPE RESOLVER -- the flip signals
        consumed ONCE here (the temporal rule: the LAST explicit intent
        wins -- a pick the endpoint made after another simply replaced
        it in the ControlBox, so co-pending signals read in the order
        template > direct > the rest).  The document is ONE write turn:
        the resolution stashes the write STRUCTURE (dialect + skeleton)
        for the writer prompt and the outline's announce event for
        ``write_intro``, and ALWAYS defers to the single write.

        1. the reader's DIRECT pick with no later template pending --
           every deliverable signal dies with the intent: the route
           outline (the structure the request brought) exactly like the
           model's minted skeleton -- the run stays a plain answer;
        2. the reader's template pick -- its OWN sections are the
           binding skeleton (the boundary re-mint gate retired with the
           per-section synthesis: one more LLM call saved -- the writer
           adapts the wording itself);
        3. the route-time outline -- the rail's dialect pick rebinds it;
        4. the ``set_deliverable`` tool's already-minted skeleton (the
           model's flip; the reader's picks above outrank it);
        5. the reader's shape pick on an outline-less run -- the picked
           dialect alone (no skeleton minted; the writer structures the
           document itself).

        Consumed control channels stay consumed (one resolution per
        run)."""
        _ = tally
        raw_pick = handle.control.take_shape() if handle is not None else None
        direct_pick = raw_pick == "direct"
        template_pick = handle.control.take_template() if handle is not None else None
        flip = state.take_flip_deliverable()
        shape_pick = None if raw_pick in (None, "direct") else raw_pick == "deck"
        if direct_pick and template_pick is None:
            return None
        doc: dict[str, t.Any] | None = None
        if template_pick is not None:
            deck = shape_pick if shape_pick is not None else deck_requested
            skeleton = {
                "title": research_q[:80],
                "subtitle": "",
                "template": str(template_pick.get("name") or "template"),
                "sections": [
                    {
                        "id": f"s{i + 1}",
                        "title": str(s.get("title") or "").strip()[:120],
                        "brief": str(s.get("brief") or "").strip()[:300],
                        "key_questions": [str(q).strip()[:200] for q in (s.get("key_questions") or [])][:3],
                        "status": "pending",
                    }
                    for i, s in enumerate(template_pick.get("sections") or [])
                    if str(s.get("title") or "").strip()
                ],
            }
            doc = {"deck": deck, "outline": skeleton, "template": template_pick}
            write_intro_events.append(_outline_announce(skeleton, deck))
        elif outline is not None:
            deck = shape_pick if shape_pick is not None else deck_requested
            doc = {"deck": deck, "outline": outline, "template": None}
            write_intro_events.append(_outline_announce(outline, deck))
        elif flip is not None:
            flip_outline = (flip or {}).get("outline")
            deck = shape_pick if shape_pick is not None else bool((flip or {}).get("deck"))
            doc = {"deck": deck, "outline": flip_outline, "template": None}
            if flip_outline:
                write_intro_events.append(_outline_announce(flip_outline, deck))
        elif shape_pick is not None:
            doc = {"deck": shape_pick, "outline": None, "template": None}
        if doc is not None:
            write_structure.append(doc)
        return None

    def assign_past_sources() -> list[dict[str, t.Any]]:
        """Number the recalled past-research sources AFTER the live feed's
        final [n] (idempotent: the pre-write sources event and the writer
        prompt share one assignment).  A url the researcher already
        numbered (a ``recall_history`` tool match, a re-read) keeps ITS
        number -- the same page never rides two [n] labels."""
        if not past_sources:
            return []
        if not past_ref:
            for item in past_sources:
                if state.reg.known(reader.normalize_url(item["url"])) is not None:
                    continue
                past_ref.append({**item, "n": state.next_n, "history": True})
                state.next_n += 1
        return past_ref

    async def write(halt: str | None) -> list[dict[str, t.Any]]:
        messages = writer_messages(
            research_q,
            lang,
            history,
            state.feed,
            mode,
            halt,
            state.round_no >= max_rounds,
            sources_base,
            galleries_on=bool(state.reg.gallery_pool),
            # the images example must match what image_proxify actually
            # emitted into this request's feed (same preference check,
            # captured on the request thread above):
            # a proxied-shape example on a raw-url deployment teaches the
            # model to copy a prefix the whitelist will reject
            images_proxied=images_proxied,
            past_sources=assign_past_sources(),
            relevance=await _relevance_order(research_q, state.feed, account=state.account),
            findings=state.facts,
            gaps=state.gaps,
            procedures=[
                str(m.get("content") or "")
                for m in user_memories or []
                if m.get("kind") == "procedure" and str(m.get("content") or "").strip()
            ],
            tz=user_tz,
            user_name=user_name,
            structure=write_structure[0] if write_structure else None,
        )
        if state.image_archive:
            # the shots the researcher took ride into the write turn too:
            # writer_messages rebuilds the conversation from the feed, and
            # the feed's "screenshot attached" line alone taught the writer
            # to answer it cannot look at screenshots (the research turns
            # SAW the image -- only the rebuilt write context lost it)
            messages = [*messages, *state.image_archive]
        return messages

    def continuation() -> str | None:
        # the ledger-closure contract: a run may stop researching only
        # when BOTH open lists are empty -- otherwise the note names them
        # and the loop runs another turn (the loop caps the nudges)
        tasks, gaps = state.ledger_open_items()
        return continuation_note(tasks, gaps) if tasks or gaps else None

    def gallery_validator(body: str) -> list[dict[str, t.Any]]:
        """The zjs-images fence body -> validated gallery items: every URL
        must resolve to the run's image registry -- verbatim, or as the raw
        image the pooled proxy key wraps (the writer copies the clean URL;
        see :meth:`SourcesRegistry.gallery_match`).  An unseen URL is
        dropped: the prompt says never invent one, this is the
        enforcement."""
        value = parse_fence_json(body)
        urls = value if isinstance(value, list) else []
        items: list[dict[str, t.Any]] = []
        for url in urls[:4]:
            match = state.reg.gallery_match(str(url or ""))
            if match is not None:
                items.append({"u": match[0], "n": match[1]})
        return items

    # THE RUN HOST: the handle exists BEFORE the loop generator (the
    # loop's control hooks close over it) -- the loop then executes on a
    # driver thread, events publish into the handle and this response
    # degrades into the first SUBSCRIBER -- a dropped connection detaches
    # instead of killing the run (reattach with X-Zjs-Run-Id + after_seq:
    # the same run).  EVERY research run LINGERS (the owner's default,
    # 2026-10-14): a closed tab never wraps it -- the run researches
    # until the ledger closes (the stall/runaway guards still bound it),
    # only the explicit stop/wrap-up directives end it early, and the
    # journal keeps the ending for the late collector across restarts
    # and beyond the terminal TTL.
    handle = run_host.register(linger=True)

    # the direct-answer pick's STATE-SIDE withdrawal: the drained steer's
    # structured meta reaches back here (the loop's round boundary, the
    # driver thread) so the remaining research rounds see the withdrawal
    # too -- the route skeleton and its entity screen stop steering the
    # researcher, and the model's own set_deliverable lane behaves like
    # the outline-less run's from that moment (the write boundary holds
    # the verdict either way; this only keeps the in-flight prompts
    # honest)
    def _withdraw_route_shape(meta: t.Any) -> None:
        if isinstance(meta, dict) and meta.get("shape") == "direct":
            state.route_outline = None
            state.deliverable_entities = []

    handle.on_steer = _withdraw_route_shape

    # every research run journals: the tail a disconnected client missed
    # is exactly what nothing else preserves (the client's evt log stops
    # at its disconnect, the host buffer dies with the process / the
    # terminal TTL).  The host's callback carries (seq, line); the run
    # key closes over here.  The singleton lookup defers INTO the call --
    # the old lambda's default argument evaluated run_journal.journal()
    # at REGISTRATION, outside publish's fail-open try (a raising open
    # would have 500'd the run before it started); publish() owns the
    # append's failure handling (warn once, unhook).
    def _journal_line(seq: int, line: str, _k: str = handle.key) -> None:
        run_journal.journal().append(_k, seq, line)

    handle.journal = _journal_line
    if thread:
        # the reload matcher: the thread uuid becomes a server-side index
        # for the run -- a reloaded page whose LOCAL store came up empty
        # can still find its run by the uuid in the url.  FAIL-OPEN: the
        # journal is a durable shadow -- a broken one degrades the reload
        # matcher, it must never 500 the run itself.
        try:
            run_journal.journal().index_run(thread, handle.key, research_q, mode)
        except sqlite3.Error:
            logger.warning(
                "zjsearch ai search: journal index failed -- reload matcher degraded",
                exc_info=True,
            )
        # THE RELIABLE RESUME ADDRESS: the server knows the run key and the
        # run ordinal, so it records the address here (fail-open: the
        # store is the projection, never the run's critical path).
        if run_no > 0:
            try:
                from searx.zjsearch.store.services import (
                    writes as store_writes,
                )  # pylint: disable=import-outside-toplevel

                store_writes.save_resume(f"{thread}:{run_no}", thread, resume_key=handle.key)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.warning("zjsearch ai search: the store resume key failed", exc_info=True)
    # the subagent pump observes the run's control plane NON-destructively
    # (peek over read): a user stop/preempt must reach the RUNNING
    # subagents -- today the delegation batch blocked the stop until every
    # child burnt its own budget
    state.run_control = handle.control

    # THE TOOL SURFACE, assembled ONCE (tasks.search.surface -- one pure
    # function the smoke scripts can print): tier identity lives there.
    # Search (speed) carries the AI-Overview minimal set (no plan, no
    # ledger, no inventory -- one round has no use for them); Deep Search
    # adds the research machinery; Deep Research alone earns the
    # delegation tools; the search_tools discovery index is the MCP
    # servers' alone.
    tool_surface = build_tool_surface(
        mode=mode,
        depth_rung=depth_rung,
        browser_on=browser_on,
        recall_on=recall_on,
        has_images=bool(image_parts),
        has_outline=outline is not None,
    )
    tool_specs = tool_surface.specs
    toolset = tool_surface.toolset
    tool_notes = tool_surface.tool_notes

    if resume is not None:
        # THE CONTINUE REPLAY: the dead attempt's exact conversation (its
        # ctx checkpoints, thinking blocks stripped) + the continuation
        # note -- the loop resumes the transcript where it stopped instead
        # of building a fresh first turn.  A WRITE-DIRECT resume (the run
        # died inside the writer -- the client marks it) skips the
        # re-research: the note forbids new gathering and steers straight
        # into the write.
        resume_note = RESUME_NOTE_WRITE if resume.get("write_direct") else RESUME_NOTE
        research_messages: list[dict[str, t.Any]] = [
            *resume["messages"],
            {"role": "user", "content": resume_note},
        ]
    else:
        thread_ledger_raw = payload.get("thread_ledger") if isinstance(payload.get("thread_ledger"), dict) else None
        thread_ledger: dict[str, t.Any] | None = None
        if thread_ledger_raw:
            facts = [str(x).strip()[:300] for x in (thread_ledger_raw.get("facts") or []) if str(x).strip()][:40]
            gaps = [str(x).strip()[:200] for x in (thread_ledger_raw.get("gaps") or []) if str(x).strip()][:12]
            if facts or gaps:
                thread_ledger = {"facts": facts, "gaps": gaps}
        research_messages = initial_messages(
            research_q,
            lang,
            history,
            sources_base,
            mode,
            toolset=toolset,
            max_rounds=max_rounds,
            clarifications=clarifications if clarify_state == "answered" else "",
            clarify_skipped=clarify_state == "skipped",
            steerable=handle is not None,
            depth_rung=depth_rung,
            user_memories=memory_cap.rank_memories(user_memories, research_q),
            episodes=episodes or None,
            image_parts=image_parts or None,
            attached_files=attached_files or None,
            deliverable_entities=state.deliverable_entities,
            thread_ledger=thread_ledger,
            mcp_servers=(mcp.server_instructions() or None) if mcp.mcp_specs() else None,
            tool_notes=tool_notes or None,
            user_tz=user_tz,
            user_name=user_name,
            overview_context=(overview_ctx if mode == "overview" else None),
        )

    events = engine.run(
        cfg,
        research_messages,
        tools=tool_specs,
        executor=state.execute,
        post_round_injections=state.drain_image_injections,
        max_rounds=max_rounds,
        round_progress=round_progress(state, budget("stall_rounds", mode, 2), budget("max_seconds", mode, 0)),
        extend_budget=(
            _budget_extension_tail(cfg, research_q or q, state, max_rounds, account) if research_needed else None
        ),
        continuation=continuation,
        pre_write=state.evidence_check,
        ask_tool=ASK_USER_TOOL,
        ask_shape=_ask_shape,
        direct_answer_of=_direct_shape,
        display=lambda calls: [display_item(idx, call) for idx, call in enumerate(calls, 1)],
        # THE SHAPE RESOLVER rides every run (all three tiers): a run whose
        # boundary claims no outline defers to the single write below --
        # speed's AI-Overview-feel answer is exactly that defer
        synthesizer=synthesizer,
        writer=write,
        writer_sources=assign_past_sources,
        write_intro=lambda: list(write_intro_events),
        gallery_validator=gallery_validator,
        control=handle,
        entry_base=resume["entry_base"] if resume else 0,
        round_base=resume["round_base"] if resume else 0,
        compact_state=lambda: state_block(state),
        snapshot_extra=lambda: {"subagents": serialize_subagents(state)},
        late_feed=_late_feed(state),
    )
    # the run host's DRIVER thread pulls the loop into the handle; the
    # settle's usage merges at generation (the executor's usage dicts are
    # final), the late work trails it -- a detached client costs neither
    tail = SettleTail(
        cfg,
        research_q,
        lang,
        account=state.account,
        judgments=state.judgments,
        known_memories_fn=lambda: [
            (m.get("id") or None, str(m.get("content") or ""), str(m.get("kind") or "fact"))
            # the snapshot is the server store's active memory list (the
            # live recall pull fills it); the extractor's dedup lens reads
            # the same ids a supersession must name
            for m in (user_memories or [])
        ]
        + [(None, c, "fact") for c in state.saved_memories],
        outline_title=str(outline["title"]) if outline else None,
        clarifications=clarifications,
    )
    # the pre-flight verdicts + the attachment receipt precede the loop's
    # first event (the Decisions card opens with them) -- a FLAT event list:
    # every element is ONE wire event dict (the decisions batch is an
    # element, not a wrapper)
    driver_preamble = ([{"e": "decisions", "items": preflight}] if preflight else []) + (
        [attachment_event] if attachment_event else []
    )
    driver = threading.Thread(
        target=drive,
        args=(handle, events, tail, driver_preamble or None, projection, auth_service.capture(), started_at),
        daemon=True,
        name="zjsearch-run-driver",
    )
    driver.start()
    response = hosted_response(handle)
    if response.status_code == 502 and image_parts and not degraded:
        # the transport rejected the multimodal turn (a text-only model, a
        # vision-less gateway): the WHOLE run retries as text-only -- the
        # question itself never needed the images to be answerable.  The
        # orphaned run gets the stop instruction (its current turn runs
        # out, then the research closes without a writer).
        if projection is not None:
            projection.abandon()
        handle.control.stop()
        logger.warning("zjsearch_ask_search: multimodal request rejected -- retrying text-only")
        return _search(degraded=True)
    return response


def install(app: flask.Flask) -> None:
    """Register the AI Search route; chained from the package install.
    Stays off unless ``zjsearch.feature.ai_search.enabled`` and the shared
    transport are fully configured."""
    if not enabled():
        return
    if not llm_config.configured(llm_config.llm_cfg()):
        logger.warning("zjsearch.feature.ai_search is enabled but the transport is missing -- AI search stays off")
        return
    package = sdk_registry.sdk_missing(llm_config.llm_cfg())
    if package is not None:
        logger.warning(
            "zjsearch.feature.ai_search: the %r transport needs the %r package -- AI search stays off",
            llm_config.endpoint(llm_config.llm_cfg())[0],
            package,
        )
        return
    app.add_url_rule(apikit.rule("/runs"), "zjsearch_runs", _search, methods=["POST"])
