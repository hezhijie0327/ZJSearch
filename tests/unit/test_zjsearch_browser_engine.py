# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The browser engine's context cap: the LRU eviction of idle contexts,
the live-session protection, and the max_contexts config reader."""

import asyncio
import unittest
from unittest import mock

from searx.zjsearch.ai.browser import config as browser_config
from searx.zjsearch.ai.browser import engine


class FakeCtx:
    def __init__(self, pages: int = 0) -> None:
        self.pages = [object()] * pages
        self.closed = False

    async def close(self) -> None:
        self.closed = True


def seed(accounts: dict[str, FakeCtx], used: dict[str, float] | None = None) -> None:
    engine._state.clear()
    engine._state["contexts"] = dict(accounts)
    engine._state["last_used"] = dict(used or {})


class EvictTest(unittest.TestCase):
    """_evict_for_launch: cap the warm contexts, never kill live ones."""

    def test_evicts_the_least_recently_used_idle_context(self):
        a, b = FakeCtx(), FakeCtx()
        seed({"a": a, "b": b}, {"a": 10.0, "b": 20.0})
        with mock.patch.object(browser_config, "max_contexts", return_value=2):
            asyncio.run(engine._evict_for_launch("c"))
        self.assertNotIn("a", engine._state["contexts"])
        self.assertIn("b", engine._state["contexts"])
        self.assertTrue(a.closed)
        self.assertFalse(b.closed)

    def test_live_contexts_are_never_evicted(self):
        busy, idle = FakeCtx(pages=1), FakeCtx()
        seed({"busy": busy, "idle": idle}, {"busy": 10.0, "idle": 5.0})
        with mock.patch.object(browser_config, "max_contexts", return_value=1):
            asyncio.run(engine._evict_for_launch("c"))
        # the busy context stays (an active browse session), the idle one goes
        self.assertIn("busy", engine._state["contexts"])
        self.assertNotIn("idle", engine._state["contexts"])
        self.assertFalse(busy.closed)

    def test_all_live_launches_over_the_cap(self):
        busy = FakeCtx(pages=2)
        seed({"busy": busy}, {"busy": 10.0})
        with mock.patch.object(browser_config, "max_contexts", return_value=1):
            asyncio.run(engine._evict_for_launch("c"))
        self.assertIn("busy", engine._state["contexts"])
        self.assertFalse(busy.closed)

    def test_under_the_cap_nothing_happens(self):
        ctx = FakeCtx()
        seed({"a": ctx}, {"a": 10.0})
        with mock.patch.object(browser_config, "max_contexts", return_value=6):
            asyncio.run(engine._evict_for_launch("b"))
        self.assertFalse(ctx.closed)
        self.assertIn("a", engine._state["contexts"])

    def test_victim_growing_pages_stops_the_eviction(self):
        """A race: the scanned victim grows pages before the close -- the
        loop stops instead of spinning or killing the now-live context."""
        a, b = FakeCtx(), FakeCtx()

        async def sneaky_close(self_account, context):
            context.pages = [object()]  # grew between the scan and the close
            return False

        seed({"a": a, "b": b}, {"a": 10.0, "b": 20.0})
        with (
            mock.patch.object(browser_config, "max_contexts", return_value=1),
            mock.patch.object(engine, "_close_account", side_effect=sneaky_close),
        ):
            asyncio.run(engine._evict_for_launch("c"))
        self.assertFalse(b.closed)


class MaxContextsTest(unittest.TestCase):
    """The config reader: default 2, clamped to 1-6."""

    def _read(self, value):
        with mock.patch.object(browser_config, "cfg", return_value={"max_contexts": value}):
            return browser_config.max_contexts()

    def test_default(self):
        with mock.patch.object(browser_config, "cfg", return_value={}):
            self.assertEqual(browser_config.max_contexts(), 2)

    def test_clamps(self):
        self.assertEqual(self._read(0), 1)
        self.assertEqual(self._read(99), 6)
        self.assertEqual(self._read("3"), 3)
        self.assertEqual(self._read("x"), 2)


if __name__ == "__main__":
    unittest.main()
