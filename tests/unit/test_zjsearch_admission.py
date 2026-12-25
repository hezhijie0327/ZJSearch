# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Two-phase admission: the idempotency key behind ``POST /api/v1/runs``,
its 202 answer, and the run driver's first proof -- nothing is published
before the loop has spoken, and a run that carried images is rebuilt
text-only when the transport rejected it before that."""

import json
import unittest
from types import SimpleNamespace
from unittest import mock

import flask

from searx.zjsearch.ai.api.routes import search, search_stream
from searx.zjsearch.ai.runtime import host as run_host
from searx.zjsearch.auth import service as auth_service
from searx.zjsearch.schedule import runner

PHASE = {"e": "phase", "name": "plan"}
CTX = {"e": "ctx", "round": 0, "messages": []}
OPEN_R1 = {"e": "open", "id": 1, "kind": "research", "round": 1}
SPOKE = {"e": "think", "id": 1, "t": "hmm"}
CLOSE_SPOKE = {"e": "close", "id": 1, "ms": 5, "first_ms": 3}
CLOSE_SILENT = {"e": "close", "id": 1, "ms": 5}
SETTLE_DONE = {"e": "settle", "status": "done"}
SETTLE_ERROR = {"e": "settle", "status": "error", "halt": "the transport rejected the request"}


def kinds_of(events):
    return [str(event["e"]) for event in events]


class IsolatedHost(unittest.TestCase):
    """A private run-host registry and admission map per test."""

    def setUp(self):
        for patcher in (mock.patch.object(run_host, "_HOSTS", {}), mock.patch.object(search, "_ADMITTED", {})):
            patcher.start()
            self.addCleanup(patcher.stop)


class AdmissionTest(IsolatedHost):
    """``request_id`` is the client's idempotency key."""

    def test_same_request_id_same_run(self):
        first, replayed_first = search._admit("req-1")  # pylint: disable=protected-access
        again, replayed_again = search._admit("req-1")  # pylint: disable=protected-access
        self.assertIs(first, again)
        self.assertEqual((replayed_first, replayed_again), (False, True))

    def test_new_id_or_none_mints_new(self):
        keys = {search._admit(key)[0].key for key in ("a", "b", "", "a-new")}  # pylint: disable=protected-access
        self.assertEqual(len(keys), 4)

    def test_swept_run_is_not_replayed(self):
        first, _ = search._admit("req-1")  # pylint: disable=protected-access
        with run_host._HOSTS_LOCK:  # pylint: disable=protected-access
            del run_host._HOSTS[first.key]  # pylint: disable=protected-access
        second, replayed = search._admit("req-1")  # pylint: disable=protected-access
        self.assertFalse(replayed)
        self.assertNotEqual(first.key, second.key)

    def test_overview_handle_is_short(self):
        run, _ = search._admit("", overview=True)  # pylint: disable=protected-access
        self.assertFalse(run.linger)
        self.assertEqual(run.terminal_ttl, run_host.GRACE_DEFAULT)

    def test_admission_map_is_bounded(self):
        with mock.patch.object(search, "_ADMITTED_MAX", 3):
            for number in range(5):
                search._admit(f"req-{number}")  # pylint: disable=protected-access
        self.assertEqual(len(search._ADMITTED), 3)  # pylint: disable=protected-access
        self.assertNotIn("req-0", search._ADMITTED)  # pylint: disable=protected-access

    def test_admitted_answer_202(self):
        handle, _ = search._admit("req-1")  # pylint: disable=protected-access
        with flask.Flask("admission-test").test_request_context("/"):
            response = search._admitted(handle)  # pylint: disable=protected-access
        self.assertEqual(response.status_code, 202)
        self.assertEqual(json.loads(response.get_data(as_text=True)), {"run_key": handle.key})
        self.assertEqual(response.headers["X-Zjs-Run-Id"], handle.key)


class DriveProofTest(IsolatedHost):
    """The driver over a fake source: what it published, read back from
    the finished handle's buffer."""

    def drive(self, first, rebuilt=None, images=False):
        builds = []
        projections = []

        def open_run(degraded):
            builds.append(degraded)
            projection = mock.Mock()
            projections.append(projection)
            events = list(rebuilt if degraded else first)
            return iter(events), search_stream.SettleTail({}, "q", "en"), None, projection

        handle = run_host.register(linger=True)
        search_stream.drive(handle, (open_run, lambda: images))
        kinds = [json.loads(line).get("e") for line in handle.subscribe(0).backlog]
        return builds, kinds, projections, handle

    def test_publishes_after_proof(self):
        builds, kinds, _, _ = self.drive([PHASE, CTX, OPEN_R1, SPOKE, CLOSE_SPOKE, SETTLE_DONE])
        self.assertEqual(builds, [False])
        self.assertEqual(kinds, ["phase", "ctx", "open", "think", "close", "settle"])

    def test_silent_turn_rebuilds(self):
        # the transport rejected the first turn before its first token:
        # rebuilt text-only under the same run key, nothing of the dead
        # attempt published (one phase line, not two)
        dead = [PHASE, CTX, OPEN_R1, CLOSE_SILENT, SETTLE_DONE]
        builds, kinds, projections, _ = self.drive(dead, [PHASE, OPEN_R1, SPOKE, CLOSE_SPOKE, SETTLE_DONE], images=True)
        self.assertEqual(builds, [False, True])
        self.assertEqual(kinds, ["phase", "open", "think", "close", "settle"])
        projections[0].abandon.assert_called_once()

    def test_silent_turn_no_images(self):
        dead = [PHASE, OPEN_R1, CLOSE_SILENT, {"e": "phase", "name": "write"}, SETTLE_DONE]
        builds, kinds, projections, _ = self.drive(dead, [PHASE, SPOKE, SETTLE_DONE], images=False)
        self.assertEqual(builds, [False])
        self.assertEqual(kinds, ["phase", "open", "close", "phase", "settle"])
        projections[0].abandon.assert_not_called()

    def test_early_error_is_published(self):
        builds, kinds, _, handle = self.drive([PHASE, CTX, SETTLE_ERROR])
        self.assertEqual(builds, [False])
        self.assertEqual(kinds, ["phase", "ctx", "settle"])
        # a first subscriber meets the 502 verdict, never a silent stream
        _, _, verdict = search_stream._prime(handle, handle.subscribe(0))  # pylint: disable=protected-access
        self.assertEqual(verdict, "the transport rejected the request")

    def test_early_error_rebuilds(self):
        builds, kinds, _, _ = self.drive([PHASE, SETTLE_ERROR], [PHASE, SPOKE, SETTLE_DONE], images=True)
        self.assertEqual(builds, [False, True])
        self.assertEqual(kinds, ["phase", "think", "settle"])

    def test_later_silent_turn_ok(self):
        # a LATER turn dying is ordinary research: the writer answers from
        # the gathered material, no rebuild
        later = [
            PHASE,
            OPEN_R1,
            SPOKE,
            CLOSE_SPOKE,
            {"e": "open", "id": 2, "kind": "research", "round": 2},
            {"e": "close", "id": 2, "ms": 9},
            {"e": "phase", "name": "write"},
            SETTLE_DONE,
        ]
        builds, kinds, _, _ = self.drive(later, [PHASE, SPOKE, SETTLE_DONE], images=True)
        self.assertEqual(builds, [False])
        self.assertEqual(kinds, kinds_of(later))

    def test_exhausted_stream_settles(self):
        builds, kinds, _, _ = self.drive([PHASE, CTX])
        self.assertEqual(builds, [False])
        self.assertEqual(kinds, ["phase", "ctx", "settle"])


class _Response:  # pylint: disable=too-few-public-methods
    def __init__(self, status, body, lines):
        self.status_code = status
        self._body = body
        self.response = [f"{line}\n".encode() for line in lines]
        self.closed = False

    def get_data(self, as_text=False):
        return self._body if as_text else self._body.encode()

    def close(self):
        self.closed = True


class _Client:  # pylint: disable=too-few-public-methods
    """A scripted test client: one ``(status, body, ndjson lines)`` answer
    per POST, in order; the asked urls are kept."""

    def __init__(self, answers):
        self.answers = iter(answers)
        self.urls: list[str] = []
        self.responses: list[_Response] = []

    def post(
        self, url, json=None, headers=None
    ):  # pylint: disable=unused-argument,redefined-builtin,redefined-outer-name
        self.urls.append(url)
        response = _Response(*next(self.answers))
        self.responses.append(response)
        return response


class ScheduledRunnerTest(unittest.TestCase):
    """The scheduled runner's two calls: the admission, then the stream."""

    # the runner's two steps are module-private by design; these aliases
    # are the tests' seam
    admit = staticmethod(runner._admit)  # pylint: disable=protected-access
    invoke = staticmethod(runner._invoke)  # pylint: disable=protected-access

    def setUp(self):
        patcher = mock.patch.object(auth_service, "mode", return_value="anonymous")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_admit_returns_the_run_key(self):
        client = _Client([(202, '{"run_key": "k1"}', [])])
        self.assertEqual(self.admit(client, {"tk": "t"}, {}), ("k1", ""))

    def test_admit_reports_failures(self):
        refused = _Client([(500, "boom", [])])
        self.assertEqual(self.admit(refused, {}, {}), ("", "boom"))
        keyless = _Client([(202, "not json", [])])
        self.assertEqual(self.admit(keyless, {}, {}), ("", "the admission carried no run key"))

    def test_invoke_reads_the_attach(self):
        client = _Client([(202, '{"run_key": "k1"}', []), (200, "", ['{"e": "settle", "status": "done"}'])])
        app = SimpleNamespace(test_client=lambda: client)
        self.assertEqual(self.invoke(app, "anonymous", {"tk": "t"}), ("done", ""))
        self.assertEqual(client.urls, [runner.apikit.rule("/runs"), runner.apikit.rule("/runs/k1/stream")])
        self.assertTrue(client.responses[1].closed)

    def test_invoke_reports_a_dead_run(self):
        reason = '{"error": "upstream_error", "message": "the model transport is down"}'
        client = _Client([(202, '{"run_key": "k1"}', []), (502, reason, [])])
        app = SimpleNamespace(test_client=lambda: client)
        status, detail = self.invoke(app, "anonymous", {"tk": "t"})
        self.assertEqual((status, detail), ("error", reason))


if __name__ == "__main__":
    unittest.main()
