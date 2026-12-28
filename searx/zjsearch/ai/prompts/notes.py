# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run-level NOTES the machinery whispers to the model mid-run (or to
the writer about the run).

The honesty/progress prose lives in ONE place so the model-facing voice
stays auditable: the stall verdict, the budget-exhausted note, and the
CONTINUE contract's resume notes.  These are PLAIN strings (no XML
wrapper) -- they arrive wrapped by their caller as ``<research_note>``
blocks on the writer, or appended as user turns on the researcher.  The
agent ENGINE's own notes (loop/compact) stay next to their mechanism by
design; this module is the run layer's set."""

STALL_NOTE = (
    "The research went STALE and ended early: the latest gathering rounds only repeated"
    " earlier queries or returned no new sources.  Answer fully from the sources and tool"
    " results already gathered (with their [n]); for anything still unestablished, apply"
    " the grounding rule plainly and briefly without narrating the search."
)
"""The stall detector's verdict, handed to the writer as a research
note: the gathering ended on unproductive rounds -- honest, subject-
framed framing, never a fidelity disclaimer."""

BUDGET_NOTE = (
    "The research hit its round budget and stopped gathering -- the sources, findings and"
    " tool results above are everything the run collected.  Answer from them; name only"
    " material gaps briefly and plainly."
)
"""The writer's research note when the run spent its round budget
without stalling (the loop's own halt reason rides the settle's
``halt_reason`` for the UI flag chip)."""

RESUME_NOTE = """\
<resume_note>The transcript above is your own research from a previous
process that died mid-run -- it is complete up to the last tool results
shown. Continue it where it stands: if your ledger is not current in the
transcript, record the established facts with record_findings first
(riding alongside your next gathering calls, never as a guess before
results). Do NOT repeat searches or page reads whose results already
appear above (their sources keep their [n] numbers and duplicate queries
are refused), then continue the remaining open items and close gaps as
you settle them. The user experiences this as the same run resuming, not
a restart.</resume_note>"""
"""The CONTINUE contract's mid-research note, appended after the replayed
conversation (tool names kept to the shared ledger/plan surfaces --
``update_plan`` is only named conditionally in prose-free terms so a
speed resume never promises an absent task-list tool)."""

RESUME_NOTE_WRITE = """\
<resume_note>The transcript above is your own research from a previous
process that died during the WRITING phase -- the gathering is DONE and
the findings ledger above holds what was established. Do NOT run new
searches or page reads and do NOT re-open the task list: close with what
you have (end your turn without tool calls so the write phase produces
the report/deck from the material above). Only if a RED-LINE gap makes
the deliverable impossible may you run at most one targeted search. The
user experiences this as the same run resuming straight into the
writer.</resume_note>"""
"""The CONTINUE contract's write-phase note: the gathering is done, the
writer closes from the material on hand."""
