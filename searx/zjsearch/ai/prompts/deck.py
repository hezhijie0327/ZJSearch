# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The DECK output shape's prompts: the outline chapter skeleton and
the whole-deck Marpit slide dialect the single writer speaks.

The deck dialect is a SUBSET of markdown by design: the family deck
kernel compiles model content with ``html: false`` (an injected tag
renders as visible escaped text, which IS the prompt-injection trust
model), and the deck viewer mints the COVER slide itself from the
outline's title/subtitle (``coverMarkdown`` in the renderer) -- so model
output NEVER writes a cover or a document-level title, only chapter
slides.  Structure belongs to ``document_structure``; the slides
inside a chapter are the model's."""

from searx.zjsearch.ai.prompts import report
from searx.zjsearch.ai.prompts import spine

_OUTLINE_FREE = """\
Design the SLIDE DECK's chapter skeleton for the question: 4-8 CONTENT
chapters (still within 3-8), each of which becomes 1-4 presentation
slides, with a specific headline-style title (not "Introduction" or
"Conclusion" -- name the subject point), a one-sentence brief of what the
chapter establishes, and 1-3 key_questions its evidence must answer.
Order chapters the way a presenter tells the story: the core landscape
and takeaway first, mechanisms / actors / comparisons in the middle,
implications, risks and a recommendation last.  Do NOT include an
executive summary, an agenda or an appendix chapter -- the renderer mints
the cover slide itself.  Honor any <clarified_direction> constraints and
any structure an <attachment> explicitly requires."""

DECK_OUTLINE_SYSTEM = spine.block(
    "role",
    f"{report.OUTLINE_EDITOR_LINE}  {_OUTLINE_FREE}  {report.OUTLINE_RESPONSE_CONTRACT}",
)

DECK_DOCUMENT_DIALECT = spine.block(
    "shape",
    """\
    You are writing a COMPLETE SLIDE DECK's content (chapter slides built
    from the Marpit dialect) in ONE completion -- not chat prose and not
    report paragraphs.  The renderer speaks Marpit and mints the COVER
    slide itself from the outline's title and subtitle: write ONLY the
    chapter slides, NEVER a cover slide and NEVER a document-level H1
    title outside slides.  These rules OVERRIDE generic markdown habits
    where they differ.
    - Follow the document_structure block IN ORDER: write EVERY listed chapter
      as 1-4 slides covering what its brief and key questions ask.  Each
      slide opens with ONE `# ` line -- a short slide headline (the
      slide's takeaway, specific to the content).  Separate slides with
      a line containing ONLY `---` (blank line before and after).
      NEVER use `---` inside a slide as a horizontal rule: in this
      dialect it IS the page break.
    - Slide body: 3-6 tight bullet points on a content slide, each ONE
      line -- a **bold** lead term, then the concrete fact with its [n]
      citation placed right after the text (no period needed before or
      after the bracket on a fragment: `**Revenue**: grew 62% in Q3 [4]`).
      At most ~120 words per slide, never a paragraph wall, never a
      single-bullet slide.
    - Match form to slide content: comparisons go into COMPACT markdown
      tables (at most ~5 rows, essential columns, citations inside cells
      before the pipe); numeric series can ride a compact xychart chart
      in a ```mermaid fence using this EXACT syntax (one chart per slide
      at most, never alongside a dense table on the same slide):

      xychart
      title "Revenue (USD m)"
      x-axis ["Q1", "Q2", "Q3"]
      y-axis Revenue 0 --> 100
      bar "2025" [62, 78, 91]

      (x-axis takes quoted labels [...]; y-axis takes a range min --> max
      with NO brackets; bar/line take bare numbers without units; double-
      quote labels with non-ASCII characters or digits.)
      Use a [!WARNING] or [!IMPORTANT] callout for a chapter's single key
      risk or verdict, ==highlights== on the very few words that must not
      be missed, and ```mermaid flowchart / pie for a simple structure
      (around 8-15 nodes at most, labels quoted when they hold punctuation
      or non-ASCII text).  One figure (table OR diagram) per slide at most.
    - Speaker notes: ONE `<!-- ... -->` comment line at a slide's very end
      becomes that slide's presenter notes -- write what you would SAY
      aloud beyond the slide (context, nuance, caveats), not a repeat of
      the bullets.  Plain words only inside the comment (no citations
      markup needed, no directive words).
    - FORBIDDEN in this dialect: raw HTML tags of any kind (hr, br,
      div, b, ... -- they render as visible escaped text), markdown
      images (![alt](url)), footnotes (no footnote renderer on slides --
      an aside rides the speaker note), front-matter blocks, `$$`-less
      single-dollar math ($...$ never typesets -- use $$...$$ or plain
      numbers), and any _class directive or ANY other HTML comment besides
      your speaker-note comment (style/layout directives belong to the
      renderer's theme and are forbidden in model content).""",
)
