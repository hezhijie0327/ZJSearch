# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Ledger ids/refs/solo counter, build_table writer feed, writer signature,
and non-destructive wrap propagation into subagent controls."""

# pylint: disable=protected-access

import inspect
import queue
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from searx.zjsearch.ai.runtime import host as run_host
from searx.zjsearch.ai.tasks.search import state as search_state
from searx.zjsearch.ai.tasks.search.executor import Searches
from searx.zjsearch.ai.tasks.search.state import ChildControl, SearchesCore
from searx.zjsearch.ai.tasks.search.subagents import SubagentsMixin
from searx.zjsearch.ai.tasks.search.writer import writer_messages
from searx.zjsearch.ai.tools.build_table import BUILD_TABLE_TOOL
from searx.zjsearch.ai.tools.record_findings import (
    RECORD_FINDINGS_TOOL,
    parse_record_findings_call,
)


def _bare_state() -> SearchesCore:
    """A minimal Searches instance carrying just the ledger/feed fields."""
    st = SearchesCore.__new__(SearchesCore)
    st.facts = []
    st.gaps = []
    st._fact_seq = 0
    st._ledger_seq = 0
    st.corpus = SimpleNamespace(add=lambda *a, **k: None)
    st.account = None
    st.feed = []
    st.feed_chars = 0
    st.artifacts = []
    st._artifact_seq = 0
    st.entries = {1: {"n": 1}, 4: {"n": 4}, 9: {"n": 9}}
    st.judgments = []
    st.round_no = 0
    st.round_new_hits = 0
    st.round_learned = False
    st.round_gathered = False
    st.coverage = SimpleNamespace(task_list=[])
    st.max_rounds = 6
    st.size_noted = False
    st._search_ctx = None
    return st


class LedgerFactsTest(unittest.TestCase):
    """Fact-only ids, supersedes by printed #id and the solo counter."""

    def test_fact_ids_independent(self):
        """Gaps and dedup merges never burn fact ids; receipts print them."""
        st = _bare_state()
        with mock.patch.object(search_state.conflict_scan, "near_duplicate", return_value=None):
            w1, o1, _ = st.apply_learnings(
                {
                    "facts": [
                        {"text": "Alpha is 10 [1]", "refs": [1]},
                        {"text": "Alpha is 10 [1]", "refs": [4]},
                    ],
                    "open_gaps": [
                        {"q": "gap one", "why": "a"},
                        {"q": "gap two", "why": "b"},
                    ],
                },
                1,
            )
            self.assertEqual((w1, o1), (1, 2))
            self.assertEqual(st.facts[0]["id"], 1)
            self.assertEqual(st.facts[0]["refs"], [1, 4])
            # gaps use their own counter without shifting fact ids
            self.assertEqual([g["id"] for g in st.gaps], [1, 2])

            st.apply_learnings({"facts": [{"text": "Beta is 20 [4]", "refs": [4]}]}, 2)
            self.assertEqual([f["id"] for f in st.facts], [1, 2])

            echo = st.ledger_echo()
            self.assertIn("Active fact ids:", echo)
            self.assertIn("#1: Alpha is 10 [1]", echo)
            self.assertIn("#2: Beta is 20 [4]", echo)

            # supersedes the printed #id: old row retires, new row takes #3
            w3, _, _ = st.apply_learnings({"facts": [{"text": "Beta is 25 [4]", "refs": [4], "supersedes": 2}]}, 3)
            self.assertEqual(w3, 1)
            self.assertEqual(st.facts[1]["status"], "superseded")
            self.assertEqual(st.facts[-1]["id"], 3)
            self.assertEqual(st.facts[-1]["status"], "active")

    def test_solo_counter_scope(self):
        """0-ref tool facts never trip ONE source; denominator is cited facts."""
        st = _bare_state()
        with mock.patch.object(search_state.conflict_scan, "near_duplicate", return_value=None):
            st.apply_learnings(
                {
                    "facts": [
                        {"text": "calendar: 2026-11-11 is Wednesday"},
                        {"text": "calculate: 1.15^3 = 1.520875"},
                        {"text": "web claim A [1]", "refs": [1]},
                        {"text": "web claim B [4]", "refs": [4]},
                        {"text": "web claim C [1,4]", "refs": [1, 4]},
                    ]
                },
                1,
            )
            echo = st.ledger_echo()
            self.assertIn("2 of 3 source-cited facts rest on ONE source", echo)
            self.assertNotIn("4 of 5", echo)

        st2 = _bare_state()
        with mock.patch.object(search_state.conflict_scan, "near_duplicate", return_value=None):
            st2.apply_learnings({"facts": [{"text": "clock: 12:00:00"}]}, 1)
            self.assertNotIn("ONE source", st2.ledger_echo())

    def test_parse_revision_ids(self):
        """Schema sanitizer keeps numeric supersedes/retracts ids."""
        parsed = parse_record_findings_call(
            {"arguments": '{"facts": [{"text": "new [1]", "refs": [1], "supersedes": 3}]}'}
        )
        self.assertEqual(parsed["facts"][0].get("supersedes"), 3)
        self.assertEqual(RECORD_FINDINGS_TOOL, "record_findings")


class BuildTableFeedTest(unittest.TestCase):
    """A recorded build_table matrix enters state.feed for the writer."""

    def test_table_reaches_feed(self):
        """execute() appends the validated table to feed and tells the model."""
        st = _bare_state()
        disp = Searches.__new__(Searches)
        for k, v in st.__dict__.items():
            setattr(disp, k, v)
        # coverage / paid flags used at the tail of execute
        disp.paid_ok = False
        call = {
            "name": BUILD_TABLE_TOOL,
            "arguments": (
                '{"title": "Context windows", "columns": ["Model", "Window"],'
                ' "rows": [{"cells": ["A", "128K"], "refs": [1, 99]},'
                ' {"cells": ["B"], "refs": [4]}], "note": "official specs"}'
            ),
        }
        events = list(disp.execute([call]))
        self.assertEqual(len(disp.artifacts), 1)
        # [99] was never minted -> stripped from row refs
        self.assertEqual(disp.artifacts[0]["rows"][0]["refs"], [1])
        joined_feed = "\n\n".join(disp.feed)
        self.assertIn("| Model | Window |", joined_feed)
        self.assertIn("| A | 128K [1] |", joined_feed)
        self.assertIn("| B | [4] |", joined_feed)  # padded short row stays clean
        self.assertIn("Table matrix recorded -- Context windows", joined_feed)
        tool_results = [e[1] for e in events if e[0] == "tool_results"]
        self.assertTrue(tool_results)
        receipt = tool_results[0][0][1]
        self.assertIn("is now in the writer's", receipt)
        self.assertNotIn("are NOT passed into the writer", receipt)


class WriterFindingsAndSignatureTest(unittest.TestCase):
    """writer_messages has no dead direct branch and keeps finding refs."""

    def test_no_direct_branch(self):
        """The legacy direct parameter no longer exists on writer_messages."""
        params = inspect.signature(writer_messages).parameters
        self.assertNotIn("direct", params)

    def test_finding_refs_once(self):
        """Missing refs append once; inline refs are not duplicated."""
        facts = [
            {"text": "claim without marks", "refs": [4, 9], "status": "active"},
            {"text": "claim with marks [4,7]", "refs": [4, 7], "status": "active"},
            {"text": "tool result", "refs": [], "status": "active"},
            {"text": "old superseded [2]", "refs": [2], "status": "superseded"},
        ]
        msgs = writer_messages("q", "zh-CN", [], ["[4] a"], "balanced", None, False, 0, findings=facts)
        system = "\n".join(str(m.get("content") or "") for m in msgs if m.get("role") == "system")
        self.assertIn("- claim without marks [4,9]", system)
        self.assertIn("- claim with marks [4,7]\n", system)
        self.assertNotIn("claim with marks [4,7] [4,7]", system)
        self.assertIn("- tool result\n", system)
        self.assertNotIn("old superseded [2]", system)


class WrapPropagationTest(unittest.TestCase):
    """Wrap reaches ChildControls non-destructively; stop outranks wrap."""

    def test_child_wrap_flags(self):
        """ChildControl exposes wrap directives and never interrupts on wrap."""
        ctl = ChildControl()
        self.assertEqual(ctl.directives(), [])
        ctl.wrap()
        self.assertTrue(ctl.wrapping)
        self.assertEqual(ctl.directives(), [{"action": "wrap"}])
        self.assertIsNone(ctl.interrupt())
        ctl.stop()
        self.assertEqual(ctl.directives(), [{"action": "stop"}])
        self.assertEqual(ctl.interrupt(), ("stop", ""))
        ctl.reset()
        self.assertEqual(ctl.directives(), [])
        self.assertFalse(ctl.wrapping)
        self.assertFalse(ctl.stopped)

    def test_handle_wrap_marks_box(self):
        """RunHandle.wrap marks the ControlBox that state.run_control points to."""
        h = run_host.RunHandle.__new__(run_host.RunHandle)
        h._lock = threading.Lock()
        h._wrap = False
        h.control = run_host.ControlBox()
        self.assertFalse(h.control.wrapping())
        run_host.RunHandle.wrap(h)
        self.assertTrue(h.control.wrapping())

    def test_pump_pushes_wrap(self):
        """A pending run wrap reaches every running child's ChildControl."""
        mixin = SubagentsMixin.__new__(SubagentsMixin)
        mixin.run_control = run_host.ControlBox()
        mixin.run_control.wrap()
        ctl = ChildControl()
        handles = {
            1: SimpleNamespace(control=ctl, gid=1001, turn_base=0, turn_top=0, key="S1"),
        }
        q = queue.Queue()
        q.put(None)
        list(mixin._interleave({1: q}, handles))
        self.assertTrue(ctl.wrapping)
        self.assertFalse(ctl.stopped)


if __name__ == "__main__":
    unittest.main()
