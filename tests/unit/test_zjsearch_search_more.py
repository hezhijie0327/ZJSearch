# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The search_more lane: the feed builder's mint/dedup mirror, the tool
call's sanitize, and the server-side thread ledger's fold."""

import json
import unittest
from unittest import mock

from searx.zjsearch.ai.tasks.search import feed
from searx.zjsearch.ai.tools import search_more


class FakeReg:
    """The registry API surface more_feed touches."""

    def __init__(self, known=None):
        self._known = dict(known or {})
        self._next = 10

    def known(self, url):
        return self._known.get(url)

    def mint(self):
        self._next += 1
        return self._next

    def note_url(self, url, n):
        self._known[url] = n

    def note_meta(self, url, title, content):
        pass

    def note_gallery(self, img, n):
        pass


def item(url, title="t", content="c", category="general"):
    return {
        "url": url,
        "title_text": title,
        "content_text": content,
        "netloc": url.split("//")[-1].split("/")[0],
        "favicon": "",
        "category": category,
        "engines": ["demo"],
        "score": 1.0,
        "pretty_url": url,
        "published_date": "2026-01-02",
    }


class MoreFeedTest(unittest.TestCase):
    def test_mints_fresh_hits_in_ranked_order(self):
        reg = FakeReg()
        block, entries = feed.more_feed(reg, "q", [item("https://a.example/1"), item("https://a.example/2")], 10)
        self.assertEqual(len(entries), 2)
        self.assertEqual([e["n"] for e in entries], [11, 12])
        self.assertIn("[11] (2026-01-02) https://a.example/1", block)

    def test_skips_known_urls(self):
        reg = FakeReg({"https://a.example/1": 4})
        block, entries = feed.more_feed(reg, "q", [item("https://a.example/1"), item("https://a.example/2")], 1)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["url"], "https://a.example/2")

    def test_count_bounds_the_pull(self):
        reg = FakeReg()
        items = [item(f"https://a.example/{i}") for i in range(5)]
        block, entries = feed.more_feed(reg, "q", items, 3)
        self.assertEqual(len(entries), 3)


class ParseCallTest(unittest.TestCase):
    def test_sanitizes(self):
        call = {"arguments": json.dumps({"query": "  q  ", "count": 99})}
        self.assertEqual(search_more.parse_call(call), ("q", 20))
        self.assertEqual(search_more.parse_call({"arguments": "{}"}), ("", 10))
        self.assertEqual(search_more.parse_call({"arguments": json.dumps({"count": "x"})}), ("", 10))


class ThreadLedgerTest(unittest.TestCase):
    """reads.thread_ledger: the client fold's mirror over the run_events."""

    def _rows(self, *snapshots):
        return [
            {
                "run_id": run,
                "payload_json": json.dumps({"e": "findings", "items": items, "gaps": gaps}),
            }
            for run, items, gaps in snapshots
        ]

    def _read(self):
        from searx.zjsearch.store.services import reads

        with (
            mock.patch.object(reads.db, "current_account", return_value="a1"),
            mock.patch.object(reads.db, "read", return_value=self.rows),
        ):
            return reads.thread_ledger("t")

    def test_active_facts_then_open_gaps(self):
        self.rows = self._rows(
            (
                "t:1",
                [
                    {"text": "f1", "status": "active"},
                    {"text": "old", "status": "superseded"},
                ],
                [{"q": "g1", "status": "open"}, {"q": "closed", "status": "closed"}],
            )
        )
        self.assertEqual(self._read(), {"facts": ["f1"], "gaps": ["g1"]})

    def test_last_snapshot_per_run_and_dedup_across_both(self):
        self.rows = self._rows(
            ("t:1", [{"text": "f1", "status": "active"}], []),
            (
                "t:1",
                [
                    {"text": "f1", "status": "active"},
                    {"text": "f2", "status": "active"},
                ],
                [],
            ),
            (
                "t:2",
                [{"text": "shared", "status": "active"}],
                [{"q": "f2", "status": "open"}],
            ),
        )
        self.assertEqual(self._read(), {"facts": ["f1", "f2", "shared"], "gaps": []})

    def test_caps(self):
        self.rows = self._rows(
            (
                "t:1",
                [{"text": f"f{i}", "status": "active"} for i in range(50)],
                [{"q": f"g{i}", "status": "open"} for i in range(20)],
            )
        )
        out = self._read()
        self.assertEqual(len(out["facts"]), 40)
        self.assertEqual(len(out["gaps"]), 12)

    def test_no_ledger_answers_none(self):
        self.rows = [{"run_id": "t:1", "payload_json": json.dumps({"e": "say"})}]
        self.assertIsNone(self._read())


if __name__ == "__main__":
    unittest.main()
