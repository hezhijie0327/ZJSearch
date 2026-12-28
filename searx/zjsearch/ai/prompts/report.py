# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The REPORT output shape's prompts: the outline editor and the
single-write report document contract.  The document is ONE write turn
on the shared loop -- the outline (template or flip-minted skeleton)
rides the writer prompt inside ``<document_structure>`` as the binding
skeleton; there is no per-section synthesis anymore.

The deck (:py:mod:`prompts.deck`) shares the outline editor's role line,
JSON schema and response contract defined HERE -- one edit lands on both
document skeletons."""

from searx.zjsearch.ai.prompts import spine

OUTLINE_EDITOR_LINE = "You are the outline editor of a research desk."
"""Both outline completions' role line -- one research desk, two deliverables."""

OUTLINE_RESPONSE_CONTRACT = (
    'Respond with ONLY JSON matching the requested schema: '
    '{"title": "...", "subtitle": "...", "sections": [{"title": "...", "brief": "...", "key_questions": ["..."]}]}'
)
"""The JSON shape every outline completion answers with -- exactly the
fields ``OUTLINE_SCHEMA`` declares and ``_parse_outline`` reads (the
retired ``entities`` list was never in the schema or reader)."""

OUTLINE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "subtitle": {"type": "string"},
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "brief": {"type": "string"},
                    "key_questions": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["title", "brief"],
            },
        },
    },
    "required": ["title", "subtitle", "sections"],
}

_OUTLINE_FREE = """\
Design the report's section skeleton for the question: 4-8 CONTENT
sections, each with a specific, subject-matter title (never "Introduction",
"Background", "Conclusion" or "Summary" -- name the actual question or
theme that section answers), a one-sentence brief stating what the section
must establish (the point, not a topic label), and 1-3 sharp key_questions
the section's evidence must answer.  Order sections the way a decision-
maker reads: the core landscape and answer first, mechanisms / actors /
comparisons in the middle, disagreements, risks and implications last.
Do NOT include an executive summary, a methodology note or an appendix.
Honor any <clarified_direction> constraints and any structure or framework
an <attachment> requires (a binding house framework shapes the sections
rather than these defaults, still within 3-8 sections); if prior research
topics are listed, build on or differentiate from them rather than
repeating them verbatim."""

OUTLINE_SYSTEM = spine.block(
    "role",
    f"{OUTLINE_EDITOR_LINE}  {_OUTLINE_FREE}  {OUTLINE_RESPONSE_CONTRACT}",
)

REPORT_DOCUMENT_SHAPE = spine.block(
    "shape",
    """\
    You are writing a COMPLETE RESEARCH REPORT (a document deliverable)
    in ONE completion -- not a chat answer.
    - The document_structure block is the BINDING skeleton: open with the
      report's title as ONE "# " H1 line (use its
      title), then a 1-2 sentence lead stating what the report
      establishes (the core finding or judgment, never a throat-clearing
      preamble), then write EVERY listed section in the given order
      under its exact "## " title, covering what its brief and key
      questions demand.  Use "###" sub-headings when a section has 2+
      distinct sub-facets.  Never add an executive summary, methodology,
      appendix or conclusion section that is not in the skeleton.
    - Develop each section in tight analytical paragraphs plus the
      structures that earn their place: entity x metric matrices as
      markdown tables (essential columns, concise cells, citations INSIDE
      the cells before the pipe -- never after a row's closing pipe),
      numeric series as a ```mermaid xychart chart following the grammar's
      xychart rules, and a key verdict or sharpest risk as a [!WARNING]
      or [!IMPORTANT] callout where it must not be missed (sparingly).
    - Numbers and citations DENSELY: every load-bearing figure or claim
      carries its [n] right after the sentence's punctuation or inside
      its table cell, on sources whose provided text supports it.  Never
      write [*] and never format a cited source as a markdown link.
    - Synthesize across sources rather than listing source by source;
      reconcile conflicting figures openly with dates and bases.  If key
      material is missing from the provided sources, state the specific
      gap in one short clause (about the subject, never about your
      search) and move on -- never pad, never invent a number.""",
)
