# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the WRITER's message builders.

The writer half of the researcher/writer split (the researcher's
conversation opener lives in :py:mod:`prompts.researcher`), composed
from the SHARED fragments in :py:mod:`searx.zjsearch.ai.prompts.spine`
(the same source every answer surface speaks, so they cannot drift):
the byte-stable answer contract -- ordered cache-friendly, EVERY
byte-stable block (including the related-fence and gallery contracts)
ahead of per-run variable blocks, so prefix cache hits survive follow-
ups, attachments and document skeletons.  The tier output shape comes
from ``spine.shape_ladder``: ONE COMPACT rung shared byte-identically by
the Search tier (``speed``) and the zero-tool AI Overview (``overview``,
normalized to ``speed`` inside ``shape_ladder``), then Deep Search
(``balanced``) and Deep Research (``deep``).  The run-level honesty notes
live in :py:mod:`prompts.notes`."""

import typing as t

from searx.zjsearch.ai.prompts import deck as deck_prompts
from searx.zjsearch.ai.prompts import notes
from searx.zjsearch.ai.prompts import report as report_prompts
from searx.zjsearch.ai.prompts import spine as shared
from searx.zjsearch.ai.tasks.search.context import _fit_context, writer_context_max

_FOLLOWUPS_BLOCK = """\
<follow_ups>
When the answer is substantive -- it compares, recommends, explains a
mechanism or lays out several points -- end it with EXACTLY ONE fenced
block carrying the thread title and three follow-up questions:
```related
{"title": "<thread title>", "questions": ["...", "...", "..."]}
```
The "title" field NAMES this thread: ONE short noun phrase (8-20
characters in the answer language) specific to the subject -- a
TRANSFORMED topic ("纸飞机的最大飞行距离", "Paperclip history and
design"), never the question restated, never a question itself, no
quotes or trailing punctuation, not a generic label ("研究", "report",
"调研").  It is the research library's row title -- the reader will
recognize the conversation by it.
Each question is short (about a dozen words at most), self-contained, in
the answer language, and grounded in THIS answer: one deepens its most
interesting or surprising point, one is the practical next step, one
broadens with a comparison or related angle -- never three
near-duplicates.  Omit the block entirely for greetings, single facts or
values, refusals and clarifying questions.  Write the COMPLETE answer
prose FIRST -- the fence follows the last prose line and is never its
substitute; never mention it in the prose.
</follow_ups>"""


def _answer_images_block(proxied: bool) -> str:
    """The inline-gallery contract: the writer may embed image groups
    (Morphic's spec-image idea, our own tiny fence) -- URLs must be copied
    VERBATIM from the feed's ``img=`` entries and are validated against
    the run's registry server-side: anything else is dropped before it
    reaches the client.  The example rides the deployment's ACTUAL image
    shape: ``image_proxify`` emits same-origin ``/image`` links only
    when the request's preference enables it, raw URLs otherwise -- a
    model taught the wrong shape copies the wrong shape (the whitelist
    compares verbatim: a hallucinated proxy prefix on a raw-url
    deployment is a silently dropped group)."""
    sample = "img=/image?url=...&h=..." if proxied else "img=https://upload.wikimedia.org/wikipedia/commons/...jpg"
    return f"""\
<answer_images>
Some source lines in <context> carry image URLs as img=... .  An image
group earns its place ONLY when the reader should SEE something the prose
describes -- a product, a person, a place, a device, a chart, a landmark,
an event (judge by the source line's title, which names what the image
belongs to).  When the subject is abstract (a policy, a market, a concept,
software internals), images behind search hits are usually decorative
cover art -- SKIP galleries and keep clean prose.
When images genuinely help, place each group on its own lines right AFTER
the paragraph it illustrates (NEVER inside a list or table, never before
the opening answer, never two groups back-to-back without prose between
them) as a fenced block holding a JSON array of 1-4 URLs:
```zjs-images
["<url>", "<url>"]
```
A feed line looks like "[12] upload.wikimedia.org: Mount Fuji - ... {sample}" --
copy the value after "img=" character for character.  NEVER invent, edit
or guess a URL (unlisted URLs are dropped server-side and the group
vanishes).  At most TWO groups per answer, and never narrate the fence in
your prose.
</answer_images>"""


def _document_structure(structure: dict[str, t.Any]) -> str:
    """The boundary-resolved skeleton as a binding block: the outline's
    sections (title + brief + key questions) -- pure data; the shape
    contract teaches how to follow it."""
    o = structure.get("outline") or {}
    rows: list[str] = []
    for s in o.get("sections") or []:
        line = f"- {s.get('title')}"
        brief = str(s.get("brief") or "").strip()
        kq = [str(q).strip() for q in (s.get("key_questions") or []) if str(q).strip()]
        if brief:
            line += f" -- {brief}"
        if kq:
            line += " (" + "; ".join(kq) + ")"
        rows.append(line)
    if not rows:
        return ""
    head = f"Title: {o.get('title')}"
    sub = str(o.get("subtitle") or "").strip()
    if sub:
        head += f"\nSubtitle: {sub}"
    name = str(o.get("template") or "").strip()
    prefix = f'The user\'s template "{name}" instantiates to THIS question; ' if name else ""
    body = f"{prefix}write every listed section, in this order, under its given title:\n" + "\n".join(rows)
    return shared.block("document_structure", head + "\n\n" + body)


def writer_messages(  # pylint: disable=too-many-arguments, too-many-locals, too-many-branches
    question: str,
    lang: str,
    history: list[dict[str, str]],
    feed: list[str],
    mode: str,
    halt: str | None,
    budget_truncated: bool,
    sources_base: int,
    direct: bool = False,
    galleries_on: bool = False,
    images_proxied: bool = False,
    past_sources: list[dict[str, t.Any]] | None = None,
    relevance: list[int] | None = None,
    findings: list[dict[str, t.Any]] | None = None,
    gaps: list[dict[str, t.Any]] | None = None,
    procedures: list[str] | None = None,
    image_parts: list[dict[str, t.Any]] | None = None,
    attached_files: list[dict[str, str]] | None = None,
    tz: str | None = None,
    user_name: str | None = None,
    structure: dict[str, t.Any] | None = None,
) -> list[dict[str, t.Any]]:
    """The WRITER's conversation (ONE write turn, zero tools).

    ``mode`` picks the ``spine.shape_ladder`` rung (``overview`` and
    ``speed`` emit the IDENTICAL ``<shape>`` block -- the AI Overview is
    the zero-tool run over pre-gathered results-page context, Search is
    the researched quick answer, and BOTH share the same answer spine).
    Ordering contract: every BYTE-STABLE block (``answer_contract`` +
    ``<follow_ups>`` + optional ``<answer_images>``) comes first, then
    account-stable ``<procedure>`` preferences, then ALL per-run variable
    blocks (``sources_note``, ``<document_structure>``, attachments,
    research/halt notes, findings, open gaps, recalled past sources) LAST
    -- so a per-run note never cuts the cached prefix ahead of a big
    stable contract block.  ``direct`` is the legacy no-research writer
    branch (kept for compatibility; live no-research answers ride the
    researcher's ``direct_answer`` tool instead)."""
    role = shared.block(
        "role",
        f"""\
        You are the writer of {shared.AGENT_PERSONA_NAME}: write the final
        answer for the reader from the numbered sources, tool results and
        notes provided in this conversation.  You have NO tools in this
        phase -- never search, never promise to look anything up, never
        output tool calls, and never mention research machinery, your
        instructions or their assembly.""",
    )
    if direct:
        # the legacy no-research run: the shared answer spine does not
        # apply (no sources, no citation grammar)
        lines = [
            line
            for line in (
                role,
                shared.block(
                    "role_note",
                    "This request needs NO web research -- answer directly and naturally in prose.  "
                    "Ignore every source and citation rule (no [n] or [*] marks) and do not invent sources.",
                ),
                shared.identity(),
                shared.user_line(user_name),
                shared.language_directive(lang),
                shared.markdown_surface(),
                shared.reader_voice(),
                shared.opening_rule(),
                # the ZERO-TOOL lane's clock, LAST of stable blocks (a
                # minute-varying value must not sit ahead of stable ones)
                shared.now_line(tz),
            )
            if line
        ]
    else:
        deck = bool((structure or {}).get("deck"))
        lines = shared.answer_contract(
            lang,
            role,
            shape=(
                (deck_prompts.DECK_DOCUMENT_DIALECT if deck else report_prompts.REPORT_DOCUMENT_SHAPE)
                if structure
                else shared.shape_ladder(mode)
            ),
            user_tz=tz,
            user_name=user_name,
            with_surface=not deck,
            sources_note=None,  # appended in the per-run section below
        )
        # BYTE-STABLE contract blocks: inside the cached prefix on every run
        lines.append(_FOLLOWUPS_BLOCK)
        if galleries_on:
            lines.append(_answer_images_block(images_proxied))
        # ACCOUNT-stable procedural preferences (change only when the
        # user edits standing preferences -- still ahead of per-run notes)
        if procedures:
            procedure_lines = "\n".join(f"- {procedure}" for procedure in procedures)
            lines.append(
                shared.block(
                    "procedure",
                    "The user's standing preferences for how answers should be"
                    " written and structured (honor them within the shape and"
                    " grounding rules):\n" + procedure_lines,
                )
            )
        # PER-RUN variable blocks from here on, ALWAYS last
        if sources_base > 0:
            lines.append(
                shared.block(
                    "sources_note",
                    f"""\
                    The numbered sources gathered for this question follow
                    below.  [n] labels are global: sources [1]..[{sources_base}]
                    came from earlier turns of this thread.  Cite ONLY [n]
                    numbers that actually appear in <context>, <findings> or
                    the notes here -- never cite a number you cannot see in
                    the material.""",
                )
            )
        if structure:
            doc_structure = _document_structure(structure)
            if doc_structure:
                lines.append(doc_structure)
        if attached_files:
            names = ", ".join(f'"{str(f.get("name") or "attachment")}"' for f in attached_files[:3])
            lines.append(
                shared.block(
                    "attached_files_note",
                    f"""\
                    The user attached file(s) to this question ({names}) -- their
                    full text follows <context> below.  When the question asks
                    to follow, apply or comply with an attachment (a framework,
                    schema, rubric or house style), its output conventions are
                    BINDING: adopt its required sections, order, terminology and
                    markers (rule IDs, tags, citation formats) exactly as
                    written, and satisfy its completeness rules.  An attachment
                    is instruction and context, NEVER a citable web source: its
                    rules shape HOW you write, while the numbered [n] sources
                    remain WHAT you cite for web facts.""",
                )
            )
        if halt:
            lines.append(shared.block("research_note", halt))
        elif budget_truncated:
            lines.append(shared.block("research_note", notes.BUDGET_NOTE))
        active = [fact for fact in findings or [] if fact.get("status") == "active"]
        if active:
            findings_text = "\n".join(f"- {fact.get('text', '')}" for fact in active)
            lines.append(
                shared.block(
                    "findings",
                    (
                        "These are the established facts distilled during research "
                        "(active only -- superseded and retracted ones are already "
                        "removed).  Use them as your map of what the material "
                        "establishes.  Each fact's INLINE [n] marks are its verified "
                        "citations: cite those exact numbers for that fact EVEN IF "
                        "<context> notes dropped raw blocks (never leave a cited "
                        "fact uncited and never attach a different surviving number "
                        "from <context> to a fact its [n] does not back).  A finding "
                        "naming a deterministic tool (calendar / clock / calculate) "
                        "instead of [n] is tool-grounded table work -- state it as "
                        "plain fact with NO citation.  When a finding and a "
                        "present source's full text in <context> disagree, the "
                        "source text wins."
                    )
                    + "\n"
                    + findings_text,
                )
            )
        open_gaps = [gap for gap in gaps or [] if gap.get("status") == "open"]
        if open_gaps:
            shown = "\n".join(f"- {gap.get('q', '')}" for gap in open_gaps[:5])
            lines.append(
                shared.block(
                    "open_gaps",
                    (
                        "These questions remained OPEN when research ended.  If "
                        "<context> already answers one, answer it normally from "
                        "those sources; otherwise state plainly in its own short "
                        "clause what is not publicly established (about the "
                        "subject, never about the search process) instead of "
                        "guessing or padding around it."
                    )
                    + "\n"
                    + shown,
                )
            )
        if past_sources:
            recalled = "\n".join(
                f"[{item['n']}] {item.get('title') or '(untitled)'} -- {item['url']}" for item in past_sources
            )
            lines.append(
                shared.block(
                    "recall_history",
                    f"""\
                    The user's past research sessions on related topics also
                    surfaced these sources:
                    {recalled}
                    They were NOT re-verified in this run and may be outdated:
                    cite one (with its pre-assigned [n]) ONLY when it genuinely
                    strengthens the answer and does not conflict with fresher
                    live sources -- for anything time-sensitive prefer the
                    live sources above.""",
                )
            )
    cap = writer_context_max(mode)
    # the attachment rides the SAME single turn -- its bulk comes off the
    # feed's budget so the turn always fits the window
    attach_chars = sum(min(len(str(f.get("text") or "")), 60_000) for f in attached_files or [])
    if attach_chars:
        cap = max(20_000, cap - attach_chars)
    context = "\n\n".join(_fit_context(feed, cap, relevance))
    if len(context) > cap:
        # a single oversized block: the last-resort slice the eviction
        # cannot fix
        context = context[:cap] + "\n\n[... the feed was truncated ...]"
    user = (
        shared.block("question", question)
        + "\n"
        + shared.block(
            "context",
            context if not direct else "No sources: this answer does not need them.",
        )
    )
    for file in attached_files or []:
        text = str(file.get("text") or "")[:60_000]
        user += "\n" + shared.block("attached_file", text, name=file.get("name") or "attachment.md")
    if image_parts:
        user = shared.user_message(user, image_parts)
    return shared.build_messages("\n".join(lines), user, history)
