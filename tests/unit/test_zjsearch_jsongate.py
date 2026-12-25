# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The structured-output gate's one-shot retry: a tier the provider
clearly did not run is retried on the spot, a timeout or a 4xx is not."""

import asyncio
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from searx.zjsearch.ai.llm import jsongate


class RateLimited(Exception):
    """A 429 the provider answers before running anything."""

    status_code = 429


class Rejected(Exception):
    """A 400-tier capability rejection."""

    status_code = 400


class GateRetryTest(unittest.TestCase):
    """The tiers run their coroutines on a private loop in a thread -- the
    same ``run_coroutine_threadsafe`` bridge the gates use in production."""

    # the retry seam is the gate's private machinery -- unit-tested bare
    # pylint: disable=protected-access

    def setUp(self):
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        patcher = mock.patch.object(jsongate, "get_loop", return_value=self.loop)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._close_loop)

    def _close_loop(self):
        # a cancelled coroutine finishes on its NEXT loop iteration: cancel
        # and await whatever is left before the loop stops, or a pending
        # task is garbage-collected with the loop
        async def drain():
            tasks = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        asyncio.run_coroutine_threadsafe(drain(), self.loop).result(timeout=5.0)
        self.loop.call_soon_threadsafe(self.loop.stop)

    def test_retry_delay_matrix(self):
        self.assertGreater(jsongate._gate_retry_delay(RateLimited("x"), 1), 0.0)  # noqa: SLF001
        self.assertGreater(jsongate._gate_retry_delay(ConnectionError("x"), 1), 0.0)  # noqa: SLF001
        self.assertIsNone(jsongate._gate_retry_delay(TimeoutError("x"), 1))  # noqa: SLF001
        self.assertIsNone(jsongate._gate_retry_delay(Rejected("x"), 1))  # noqa: SLF001
        self.assertIsNone(jsongate._gate_retry_delay(ValueError("x"), 1))  # noqa: SLF001
        # the budget: a third attempt earns no wait
        self.assertIsNone(jsongate._gate_retry_delay(RateLimited("x"), jsongate._GATE_RETRIES + 1))  # noqa: SLF001

    def test_transient_is_retried(self):
        calls: list[bool] = []

        async def fake_completion(messages, name, schema, strict):  # pylint: disable=unused-argument
            calls.append(strict)
            if len(calls) == 1:
                raise RateLimited("rate limited")
            return '{"ok": true}', {"input": 1}

        sdk = SimpleNamespace(json_tiers=1, kind="k", base="b", json_completion=fake_completion)
        with (
            mock.patch.object(jsongate, "resolve", return_value=sdk),
            mock.patch.object(jsongate.time, "sleep") as slept,
        ):
            with mock.patch.dict(jsongate._json_tier_cache, {}, clear=True):  # noqa: SLF001
                value, _usage = jsongate.json_completion({}, [], "gate", {"type": "object"})
        self.assertEqual(value, {"ok": True})
        self.assertEqual(calls, [True, True])
        self.assertEqual(slept.call_count, 1)

    def test_timeout_is_not_retried(self):
        calls: list[int] = []

        async def slow():
            calls.append(1)
            await asyncio.sleep(0.3)
            return "late", None

        with mock.patch.object(jsongate, "_JSON_COMPLETION_TIMEOUT", 0.05):  # noqa: SLF001
            with mock.patch.object(jsongate.time, "sleep") as slept:  # noqa: SLF001
                with self.assertRaises(TimeoutError):
                    jsongate._await_tier(slow)  # noqa: SLF001
        self.assertEqual(len(calls), 1)
        self.assertEqual(slept.call_count, 0)

    def test_rejected_tier_not_retried(self):
        calls: list[int] = []

        async def rejected():
            calls.append(1)
            raise Rejected("json_schema unsupported")

        with mock.patch.object(jsongate.time, "sleep") as slept:
            with self.assertRaises(Rejected):
                jsongate._await_tier(rejected)  # noqa: SLF001
        self.assertEqual(len(calls), 1)
        self.assertEqual(slept.call_count, 0)


if __name__ == "__main__":
    unittest.main()
