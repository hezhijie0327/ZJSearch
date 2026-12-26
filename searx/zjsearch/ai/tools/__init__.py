# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The tool registry: ONE package per tool family, centrally re-exported.

Every entry the model sees (``search_web``, ``browse``,
``update_plan``, ``record_findings``, ...) is one file here carrying
its spec (the dialect-neutral llm shape), the sanitizers that turn
untrusted call arguments into executed / displayed values, and the
service that backs it (Vane's researcher/actions split, Morphic's
lib/tools -- schema, description, parsing and execution live WITH the
tool).  ``browse`` is the one package (the session/reader machinery),
``mcp`` the external-server bridge, ``search_tools`` the discovery
instrument over the EXTERNAL long tail (the MCP servers' tools),
``rows`` the calls-event row builders; the shared text guard is
:py:mod:`core.text` (``raw_args``).

THE VISIBILITY GATE IS NOT AN AUTHORIZATION GATE.  The executor
dispatches by name over its full branch set -- a tool's handler runs
whether or not the run registered its spec (the tools array and the
prompt are a VISIBILITY decision, made in ``tasks.search.surface``).
Any tool with side effects -- spending money, fetching arbitrary URLs,
writing -- must therefore enforce its own gate INSIDE its service:
the paid-``!bang`` hold in ``search_web``'s ``_search_plan`` and the
fetch-time SSRF check behind ``inspect_image`` are the precedents.
Never treat registration as the only thing standing between the model
and a side effect.

Consumers (``tasks.search.executor``, ``api.routes``,
``prompts.researcher``) import from the package root -- the re-exports
below are the stable surface: adding a family is one file plus one
registry entry, never an edit to the importers.

THE INSTRUCTIONS CHANNEL (the MCP server-instructions pattern for
internal tools): every tool package may carry an ``INSTRUCTIONS``
constant -- the usage doctrine and discipline (how to search like a
human, when a ledger call is worth making, the delegation batching
rules).  The prompt builders inject the registered tools' instructions
as the system prompt's ``<tool_notes>`` (byte-stable per toolset, so
the prefix cache survives), while the spec's ``description`` keeps only
the call semantics -- one doctrine, one home, and it disappears from
the prompt exactly when the tool leaves the surface."""

from searx.zjsearch.ai.core.text import raw_args
from searx.zjsearch.ai.tools.ask_user import (
    ASK_USER_TOOL,
    INSTRUCTIONS as ASK_USER_INSTRUCTIONS,
    ask_user_spec,
)
from searx.zjsearch.ai.tools.build_table import (
    BUILD_TABLE_TOOL,
    INSTRUCTIONS as BUILD_TABLE_INSTRUCTIONS,
    build_table_spec,
    parse_build_table_call,
)
from searx.zjsearch.ai.tools.calculate import (
    CALCULATE_TOOL,
    INSTRUCTIONS as CALCULATE_INSTRUCTIONS,
    calculate_spec,
    parse_calculate_call,
)
from searx.zjsearch.ai.tools.calendar import (
    CALENDAR_TOOL,
    INSTRUCTIONS as CALENDAR_INSTRUCTIONS,
    calendar_spec,
)
from searx.zjsearch.ai.tools.clock import (
    CLOCK_TOOL,
    INSTRUCTIONS as CLOCK_INSTRUCTIONS,
    clock_spec,
)
from searx.zjsearch.ai.tools.delegate_research import (
    DELEGATE_RESEARCH_TOOL,
    INSTRUCTIONS as DELEGATE_INSTRUCTIONS,
    delegate_research_spec,
    parse_delegate_research_call,
)
from searx.zjsearch.ai.tools.evaluate import (
    attach_sources,
    EVALUATE_TOOL,
    INSTRUCTIONS as EVALUATE_INSTRUCTIONS,
    decision_row,
    evaluate_spec,
    parse_evaluate_call,
    parse_evaluate_detailed,
)
from searx.zjsearch.ai.tools.list_engines import (
    INSTRUCTIONS as LIST_ENGINES_INSTRUCTIONS,
    LIST_ENGINES_TOOL,
    list_engines_spec,
    run_call as list_engines_run,
)
from searx.zjsearch.ai.tools.memory import MEMORY_TOOL, INSTRUCTIONS as MEMORY_INSTRUCTIONS, memory_spec
from searx.zjsearch.ai.tools.message_subtask import (
    INSTRUCTIONS as MESSAGE_SUBTASK_INSTRUCTIONS,
    MESSAGE_SUBTASK_TOOL,
    message_subtask_spec,
    parse_message_subtask_call,
)
from searx.zjsearch.ai.tools.recall_history import (
    INSTRUCTIONS as RECALL_HISTORY_INSTRUCTIONS,
    RECALL_HISTORY_TOOL,
    parse_query,
    recall_history_spec,
)
from searx.zjsearch.ai.tools.record_findings import (
    RECORD_FINDINGS_TOOL,
    INSTRUCTIONS as RECORD_FINDINGS_INSTRUCTIONS,
    parse_record_findings_call,
    record_findings_spec,
)
from searx.zjsearch.ai.tools.rows import display_item
from searx.zjsearch.ai.tools.search_web import (
    INSTRUCTIONS as SEARCH_WEB_INSTRUCTIONS,
    SEARCH_CATEGORIES,
    SEARCH_WEB_TOOL,
    paid_bangs,
    paid_engines,
    parse_call,
    search_web_spec,
)
from searx.zjsearch.ai.tools.set_deliverable import (
    SET_DELIVERABLE_TOOL,
    INSTRUCTIONS as SET_DELIVERABLE_INSTRUCTIONS,
    parse_set_deliverable_call,
    set_deliverable_spec,
)
from searx.zjsearch.ai.tools.update_plan import (
    UPDATE_PLAN_TOOL,
    INSTRUCTIONS as UPDATE_PLAN_INSTRUCTIONS,
    parse_plan_call,
    update_plan_spec,
)
from searx.zjsearch.ai.tools.inspect_image import (
    INSTRUCTIONS as INSPECT_IMAGE_INSTRUCTIONS,
    INSPECT_IMAGE_TOOL,
    inspect_image_spec,
    parse_inspect_image_call,
)
from searx.zjsearch.ai.tools.decode_code import (
    DECODE_CODE_TOOL,
    decode_code_spec,
    parse_decode_code_call,
)
from searx.zjsearch.ai.tools.browse import (
    BROWSE_TOOL,
    INSTRUCTIONS as BROWSE_INSTRUCTIONS,
    browse_spec,
    parse_browse_call,
)
from searx.zjsearch.ai.tools.decode_code import (
    INSTRUCTIONS as DECODE_CODE_INSTRUCTIONS,
)
from searx.zjsearch.ai.tools.search_more import (
    SEARCH_MORE_TOOL,
    INSTRUCTIONS as SEARCH_MORE_INSTRUCTIONS,
    search_more_spec,
    parse_call as parse_search_more_call,
)
from searx.zjsearch.ai.tools.direct_answer import (
    DIRECT_ANSWER_TOOL,
    INSTRUCTIONS as DIRECT_ANSWER_INSTRUCTIONS,
    direct_answer_spec,
    parse_direct_answer_call,
)

TOOL_INSTRUCTIONS: dict[str, str] = {
    SEARCH_WEB_TOOL: SEARCH_WEB_INSTRUCTIONS,
    SEARCH_MORE_TOOL: SEARCH_MORE_INSTRUCTIONS,
    BROWSE_TOOL: BROWSE_INSTRUCTIONS,
    CALCULATE_TOOL: CALCULATE_INSTRUCTIONS,
    CLOCK_TOOL: CLOCK_INSTRUCTIONS,
    CALENDAR_TOOL: CALENDAR_INSTRUCTIONS,
    UPDATE_PLAN_TOOL: UPDATE_PLAN_INSTRUCTIONS,
    RECORD_FINDINGS_TOOL: RECORD_FINDINGS_INSTRUCTIONS,
    DELEGATE_RESEARCH_TOOL: DELEGATE_INSTRUCTIONS,
    MEMORY_TOOL: MEMORY_INSTRUCTIONS,
    ASK_USER_TOOL: ASK_USER_INSTRUCTIONS,
    DIRECT_ANSWER_TOOL: DIRECT_ANSWER_INSTRUCTIONS,
    EVALUATE_TOOL: EVALUATE_INSTRUCTIONS,
    LIST_ENGINES_TOOL: LIST_ENGINES_INSTRUCTIONS,
    RECALL_HISTORY_TOOL: RECALL_HISTORY_INSTRUCTIONS,
    MESSAGE_SUBTASK_TOOL: MESSAGE_SUBTASK_INSTRUCTIONS,
    INSPECT_IMAGE_TOOL: INSPECT_IMAGE_INSTRUCTIONS,
    BUILD_TABLE_TOOL: BUILD_TABLE_INSTRUCTIONS,
    SET_DELIVERABLE_TOOL: SET_DELIVERABLE_INSTRUCTIONS,
    DECODE_CODE_TOOL: DECODE_CODE_INSTRUCTIONS,
}
"""Tool name -> its INSTRUCTIONS doctrine.  The MCP symmetry holds in
full: EVERY tool carries instructions the way every MCP server does --
the spec's ``description`` is the call semantics (what it does, its
arguments), the INSTRUCTIONS constant is the doctrine (when to reach
for it, how to work it well).  The prompt builders collect the
registered tools' entries IN REGISTRATION ORDER and render them as the
system prompt's ``<tool_notes>`` (byte-stable per toolset); the
search_tools discovery rows carry them beside the schema -- a tool
absent from the surface carries no doctrine, so the gate can never
drift."""

__all__ = [
    "ASK_USER_TOOL",
    "BROWSE_TOOL",
    "BUILD_TABLE_TOOL",
    "CALCULATE_TOOL",
    "CALENDAR_TOOL",
    "CLOCK_TOOL",
    "CLOCK_INSTRUCTIONS",
    "clock_spec",
    "DECODE_CODE_TOOL",
    "DELEGATE_RESEARCH_TOOL",
    "DIRECT_ANSWER_TOOL",
    "EVALUATE_TOOL",
    "INSPECT_IMAGE_TOOL",
    "LIST_ENGINES_TOOL",
    "MEMORY_TOOL",
    "MESSAGE_SUBTASK_TOOL",
    "RECALL_HISTORY_TOOL",
    "RECORD_FINDINGS_TOOL",
    "SEARCH_CATEGORIES",
    "SEARCH_WEB_TOOL",
    "SEARCH_MORE_TOOL",
    "SEARCH_MORE_INSTRUCTIONS",
    "DECODE_CODE_TOOL",
    "DECODE_CODE_INSTRUCTIONS",
    "SET_DELIVERABLE_TOOL",
    "TOOL_INSTRUCTIONS",
    "UPDATE_PLAN_TOOL",
    "paid_bangs",
    "paid_engines",
    "ask_user_spec",
    "attach_sources",
    "browse_spec",
    "build_table_spec",
    "calculate_spec",
    "calendar_spec",
    "decision_row",
    "delegate_research_spec",
    "direct_answer_spec",
    "display_item",
    "evaluate_spec",
    "decode_code_spec",
    "inspect_image_spec",
    "list_engines_run",
    "list_engines_spec",
    "memory_spec",
    "message_subtask_spec",
    "parse_browse_call",
    "parse_build_table_call",
    "parse_calculate_call",
    "parse_call",
    "parse_decode_code_call",
    "parse_direct_answer_call",
    "parse_delegate_research_call",
    "parse_evaluate_call",
    "parse_evaluate_detailed",
    "parse_inspect_image_call",
    "parse_message_subtask_call",
    "parse_plan_call",
    "parse_query",
    "parse_record_findings_call",
    "parse_set_deliverable_call",
    "raw_args",
    "recall_history_spec",
    "record_findings_spec",
    "search_web_spec",
    "search_more_spec",
    "parse_search_more_call",
    "set_deliverable_spec",
    "update_plan_spec",
]
