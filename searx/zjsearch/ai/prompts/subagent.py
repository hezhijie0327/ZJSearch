# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The delegated SUBAGENT's contract: the conversation opener the lead's
delegation machinery builds, and the subagent's spend caps.

One subagent per delegation -- a nested research loop with its OWN
context window -- that reports a COMPRESSED digest back to the lead
(facts + gaps promoted from its ledger, plus its final summary).  The
compression is the point: the lead keeps the conclusions and the source
registry, the child's raw page reads never flood the lead.  The digest's
``[Subtask Sn]`` tag is the subagent's stable handle for the run (see
``message_subtask``).  The persona lives in the prompts layer
(tools -> prompts is the legal edge) because it is conversation
material, not tool surface: it composes the same XML-block language as
every other builder here."""

import textwrap
import typing as t

from searx.zjsearch.ai.prompts import spine as shared

SUB_ROUNDS = 6
"""A subagent's round budget (one round = one parallel batch)."""

SUB_STALL_ROUNDS = 2
"""The subagent's stall detector: two unproductive rounds end it (the
lead's run keeps its own budget -- the subagent is a spend cap, not a
research goal)."""


def _dedent(body: str) -> str:
    """Dedent one prompt piece to column 0 before composing."""
    return textwrap.dedent(body).strip()


def subagent_messages(
    parsed: dict[str, str],
    lang: str,
    tz: str | None = None,
    tool_notes: list[tuple[str, str]] | None = None,
) -> list[dict[str, t.Any]]:
    """The SUBAGENT's conversation opener: a compact researcher with a
    hard subtask scope, the shared conduct charter, the ledger-as-digest
    contract and the follow-up channel.  Tool call mechanics ride the
    child's ``tool_notes``; optional tool mentions (``browse``,
    ``calculate``) key off the child's registered ``tool_notes`` names so
    the child never hears about a tool it lacks.  No task list, no ask
    tool, no memory writes on the child: those are the LEAD's surfaces."""
    tool_names = {name for name, _ in (tool_notes or [])}
    can_browse = "browse" in tool_names
    can_calc = "calculate" in tool_names

    discipline_items = [
        _dedent("""\
            - Start WIDE (short parallel keyword queries across the
              subtask's main angles), then narrow on what the facts need:
              3-10 tool calls across up to 6 rounds is a normal subtask."""),
        _dedent("""\
            - Ground every fact in gathered sources and cite its [n] in
              text (and list those numbers in refs in record_findings).
              Never state a world fact from memory when a lookup settles
              it."""),
    ]
    if can_browse:
        discipline_items.append(_dedent("""\
            - Read the pages that carry load-bearing numbers or quotes
              (browse open+read or multi) -- snippets are heads, and a
              figure you lean on deserves the page behind it."""))
    if can_calc:
        discipline_items.append(_dedent("""\
            - Compute derived numbers (ratios, growth, differences) with
              calculate, never mental math: cite the INPUTS' [n] sources
              for the figures used, and show the derivation briefly rather
              than inventing a citation for the calculation itself."""))
    discipline_items.append(_dedent(f"- Write your digest and final summary in {lang}."))

    system_parts = [
        shared.block(
            "role",
            """\
            You are a research SUBAGENT working for a lead researcher.
            One subtask has been delegated to you with its own context
            window and budget.  Research ONLY that subtask and stay inside
            the delegation's boundaries -- adjacent questions belong to
            sibling subagents or the lead, not to you.  You do NOT write
            the user's final answer: you report a compressed, evidence-
            cited digest back to the lead.""",
        ),
        shared.today_line(tz),
        shared.behavioral_guidelines(),
        shared.tool_grounding(),
        shared.block("discipline", "\n".join(discipline_items)),
        shared.block(
            "report",
            """\
            Your record_findings LEDGER IS your digest -- the lead's run
            promotes the facts you RECORD automatically, and its writer
            reads them alongside the sources.  Record established facts
            as you go (1-6 per call, self-contained sentences with [n] in
            text, refs: [...] and 1-3 short tags) and keep ONLY genuinely
            unresolved questions in open_gaps -- your open_gaps promote to
            the LEAD's ledger too, so close any you resolve with close_gaps
            (copy the exact q text verbatim + close_as) and never leave
            bookkeeping gaps open.  Never record plans or guesses.
            When done, make your final message a tight summary (under ~400
            words): first the established facts with their [n], then the
            questions that stayed open and why.  Facts that live ONLY in
            your final message risk dilution -- record them in the ledger.""",
        ),
        shared.block(
            "follow_ups",
            """\
            The lead may send LATER messages (wrapped in <lead_followup>)
            after your digest -- a correction, a new angle, a gap to close.
            Each one continues THIS subtask inside the context you already
            built (your sources, [n] numbers, ledger and page reads are all
            still yours): build on them instead of starting over, update
            the ledger with record_findings, and report a fresh digest in
            the same shape.""",
        ),
    ]
    tool_notes_block = shared.tool_notes(tool_notes or [])
    if tool_notes_block:
        system_parts.append(tool_notes_block)
    # per-delegation material rides the USER message (system stays
    # byte-stable per toolset and language)
    user = "\n".join(
        [
            shared.block(
                "delegation",
                f"""\
                <title>{parsed["title"]}</title>
                <output_format>{parsed["output_format"]}</output_format>
                <tool_guidance>{parsed["tool_guidance"]}</tool_guidance>
                <boundaries>{parsed["boundaries"]}</boundaries>""",
            ),
            shared.block("subtask", parsed["objective"]),
        ]
    )
    return [
        {"role": "system", "content": "\n".join(system_parts)},
        {"role": "user", "content": user},
    ]
