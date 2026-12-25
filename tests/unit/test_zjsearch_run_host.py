# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run host's unit tests: the seq-stamped buffer, the subscribe /
fan-out / reattach arithmetic, the detach grace's wrap directive and the
control box's stop -- the run/reader decoupling's mechanical core."""

import json
import threading
import time
import unittest
from unittest import mock

from searx.zjsearch.ai.runtime import host as run_host


def events_of(chunks):
    """The wire events of a stream's chunks: each chunk is one coalesced
    drain, so the NDJSON lines are split back apart here."""
    return [json.loads(line) for chunk in chunks for line in chunk.splitlines() if line]


class RunHandleTest(unittest.TestCase):
    """The handle's buffer, subscription and control arithmetic -- the
    coalesced drains, the finish sentinel and the bounded subscriber lane
    included."""

    def test_publish_seqs(self):
        handle = run_host.RunHandle("k1")
        first = handle.publish({"e": "phase", "name": "plan"})
        second = handle.publish({"e": "open", "id": 1, "kind": "research", "round": 1})
        self.assertEqual(json.loads(first)["seq"], 1)
        self.assertEqual(json.loads(second)["seq"], 2)

    def test_subscribe_fanout(self):
        handle = run_host.RunHandle("k2")
        for number in range(3):
            handle.publish({"e": "think", "id": 1, "t": str(number)})
        sub = handle.subscribe(0)
        self.assertEqual(len(sub.backlog), 3)
        handle.publish({"e": "say", "id": 1, "t": "live"})
        live = handle.pull(sub, 1.0)
        self.assertEqual([json.loads(line)["t"] for line in live], ["live"])

    def test_reattach_tail(self):
        handle = run_host.RunHandle("k3")
        for number in range(5):
            handle.publish({"e": "think", "id": 1, "t": str(number)})
        sub = handle.subscribe(3)
        self.assertEqual([json.loads(line)["seq"] for line in sub.backlog], [4, 5])
        # an overlap guard downstream dedupes by seq; the backlog itself
        # never repeats a line the subscriber already saw
        self.assertEqual(json.loads(sub.backlog[0])["t"], "3")

    def test_control_snapshot_orders_pending_steers(self):
        """The control plane's rehydration snapshot: the queued guide
        steers in delivery order (the checkpoint's steers section and
        the client's pending chips read the same shape)."""
        box = run_host.ControlBox()
        box.steer("first")
        box.steer("second", meta={"shape": "direct"})
        self.assertEqual(box.snapshot()["steers"], ["first", "second"])
        box.drain_steers()
        self.assertEqual(box.snapshot()["steers"], [])

    def test_stream_heartbeats_when_quiet(self):
        """A silent stream carries the `{"e":"hb"}` transport frame every
        HEARTBEAT_S, touches the detach clock, and never touches the
        seq buffer (it is not a timeline op -- a replay never sees it)."""
        handle = run_host.RunHandle("k-hb")
        handle.publish({"e": "think", "id": 1, "t": "before"})
        before = handle._detached_at or 0.0  # the detach clock is dormant until first touched
        with (
            mock.patch.object(run_host, "POLL_SLICE", 0.01),
            mock.patch.object(run_host, "HEARTBEAT_S", 0.03),
        ):
            chunks = []
            for chunk in handle.stream():
                chunks.append(chunk)
                if any('"e":"hb"' in chunk for chunk in chunks):
                    break
        self.assertTrue(any('"e":"hb"' in chunk for chunk in chunks))
        self.assertGreater(handle._detached_at or 0.0, before)  # pylint: disable=protected-access
        # the heartbeat is not part of the buffer: a reattach replays only
        # the published timeline events
        events = [json.loads(line) for line in handle.subscribe(0).backlog]
        self.assertEqual([event["e"] for event in events], ["think"])

    def test_settle_keeps_tail(self):
        handle = run_host.RunHandle("k4")
        handle.publish({"e": "open", "id": 1, "kind": "research", "round": 1})
        handle.publish({"e": "settle", "status": "done"})
        handle.publish({"e": "related", "items": ["q1"]})
        self.assertTrue(handle.settled)
        sub = handle.subscribe(0)
        self.assertEqual(json.loads(sub.backlog[-1])["e"], "related")

    def test_detach_grace(self):
        # the run-to-completion default (linger) never expires the grace;
        # the window is a non-linger caller's mechanic
        handle = run_host.RunHandle("k5", grace_seconds=0.05, linger=False)
        handle.publish({"e": "open", "id": 1, "kind": "research", "round": 1})
        sub = handle.subscribe(0)
        self.assertFalse(handle.grace_expired())
        handle.unsubscribe(sub)
        self.assertIsNotNone(handle._detached_at)  # pylint: disable=protected-access
        time.sleep(0.08)
        self.assertTrue(handle.grace_expired())
        self.assertEqual(handle.directives(), [{"action": "wrap"}])

    def test_attach_resets_grace(self):
        handle = run_host.RunHandle("k6", grace_seconds=0.05, linger=False)
        sub = handle.subscribe(0)
        handle.unsubscribe(sub)
        time.sleep(0.08)
        # a returning subscriber resets the grace: the run is watched again
        handle.subscribe(0)
        self.assertFalse(handle.grace_expired())

    def test_stop_over_wrap(self):
        handle = run_host.RunHandle("k7", grace_seconds=0.0)
        handle.publish({"e": "open", "id": 1, "kind": "research", "round": 1})
        sub = handle.subscribe(0)
        handle.unsubscribe(sub)
        time.sleep(0.02)
        handle.control.stop()
        self.assertEqual(handle.directives(), [{"action": "stop"}])

    def test_stream_full(self):
        handle = run_host.RunHandle("k8")

        def drive():
            handle.publish({"e": "open", "id": 1, "kind": "research", "round": 1})
            handle.publish({"e": "settle", "status": "done"})
            handle.publish({"e": "related", "items": ["q1"]})
            handle.finish()

        chunks: list[str] = []

        def consume():
            chunks.extend(handle.stream(0))

        consumer = threading.Thread(target=consume)
        consumer.start()
        drive()
        consumer.join(timeout=5.0)
        self.assertFalse(consumer.is_alive())
        # each drain is ONE chunk: the consumer splits the lines apart
        self.assertEqual([event["e"] for event in events_of(chunks)], ["open", "settle", "related"])

    def test_finished_drains(self):
        handle = run_host.RunHandle("k9")
        handle.publish({"e": "open", "id": 1, "kind": "research", "round": 1})
        handle.finish()
        self.assertEqual([event["e"] for event in events_of(handle.stream(0))], ["open"])

    def test_terminal_ttl_sweep(self):
        handle = run_host.RunHandle("k10")
        run_host._HOSTS[handle.key] = handle  # pylint: disable=protected-access
        handle.publish({"e": "settle", "status": "done"})
        handle.finish()
        self.assertIsNotNone(run_host.get(handle.key))
        # force the age: a finished+settled handle past the TTL is swept
        with handle._lock:  # pylint: disable=protected-access
            handle._settled_at -= run_host.TERMINAL_TTL + 1.0  # pylint: disable=protected-access
        run_host.sweep()
        self.assertIsNone(run_host.get(handle.key))

    def test_backlog_is_one_chunk(self):
        handle = run_host.RunHandle("k11")
        for number in range(4):
            handle.publish({"e": "think", "id": 1, "t": str(number)})
        handle.finish()
        chunks = list(handle.stream(0))
        # one socket write per drain, not per line: the whole backlog is a
        # single chunk an NDJSON reader splits apart itself
        self.assertEqual(len(chunks), 1)
        self.assertEqual(len(chunks[0].splitlines()), 4)

    def test_finish_sentinel_wakes(self):
        handle = run_host.RunHandle("k12")
        handle.publish({"e": "open", "id": 1, "kind": "research", "round": 1})
        sub = handle.subscribe(0)
        started = time.monotonic()
        threading.Timer(0.1, handle.finish).start()
        # no POLL_SLICE wait: the sentinel wakes the getter the moment the
        # driver finishes
        self.assertEqual(handle.pull(sub, 5.0), [])
        self.assertLess(time.monotonic() - started, 0.9)

    def test_sentinel_behind_lines(self):
        handle = run_host.RunHandle("k17")
        sub = handle.subscribe(0)
        for number in range(3):
            handle.publish({"e": "think", "id": 1, "t": str(number)})
        handle.finish()
        # the sentinel sits BEHIND the lines: this drain returns them and
        # must remember it saw the sentinel, or the next pull parks
        self.assertEqual(len(handle.pull(sub, 1.0)), 3)
        started = time.monotonic()
        self.assertEqual(handle.pull(sub, 5.0), [])
        self.assertLess(time.monotonic() - started, 0.9)

    def test_late_attach_ends_at_once(self):
        handle = run_host.RunHandle("k13")
        handle.publish({"e": "settle", "status": "done"})
        handle.finish()
        started = time.monotonic()
        # the backlog still replays, then the stream ends without sitting
        # out a poll slice
        chunks = list(handle.stream(0))
        self.assertEqual([event["e"] for event in events_of(chunks)], ["settle"])
        self.assertLess(time.monotonic() - started, 0.9)

    def test_stalled_subscriber_dropped(self):
        handle = run_host.RunHandle("k14")
        stalled = handle.subscribe(0)
        healthy = handle.subscribe(0)
        with mock.patch.object(run_host, "SUBSCRIBER_MAX_LINES", 4):
            for number in range(4):
                handle.publish({"e": "think", "id": 1, "t": str(number)})
            # the healthy reader keeps draining; the stalled one does not
            drained = handle.pull(healthy, 1.0)
            for number in range(4, 6):
                handle.publish({"e": "think", "id": 1, "t": str(number)})
            drained += handle.pull(healthy, 1.0)
        # four lines reached the stalled reader, then it was dropped: out
        # of the fan-out, marked, woken -- the healthy sibling got them all
        self.assertTrue(stalled.overflowed)
        self.assertEqual([json.loads(line)["t"] for line in handle.pull(stalled, 1.0)], ["0", "1", "2", "3"])
        self.assertEqual(handle.pull(stalled, 1.0), [])
        self.assertFalse(healthy.overflowed)
        self.assertEqual([json.loads(line)["t"] for line in drained], ["0", "1", "2", "3", "4", "5"])

    def test_byte_bound_drops_at_once(self):
        handle = run_host.RunHandle("k15")
        sub = handle.subscribe(0)
        with mock.patch.object(run_host, "SUBSCRIBER_MAX_BYTES", 16):
            # a live frame over the byte budget drops the reader on the spot
            handle.publish({"e": "think", "id": 1, "t": "x" * 40})
        self.assertTrue(sub.overflowed)
        self.assertEqual(handle.pull(sub, 1.0), [])

    def test_byte_account_drains(self):
        handle = run_host.RunHandle("k16")
        sub = handle.subscribe(0)
        first = handle.publish({"e": "think", "id": 1, "t": "abc"})
        second = handle.publish({"e": "say", "id": 1, "t": "def"})
        self.assertEqual(sub.bytes, len(first) + len(second))
        self.assertEqual(handle.pull(sub, 1.0), [first, second])
        # the drained payload leaves the account: a reading subscriber never
        # accumulates toward the bound
        self.assertEqual(sub.bytes, 0)


class ControlBoxTest(unittest.TestCase):
    """The R2 control plane: the steer lane, the preempt slot, the
    interrupt priority and the handle's boundary directives."""

    def test_steer_fifo_and_cap(self):
        box = run_host.ControlBox()
        for number in range(run_host.MAX_PENDING_STEERS):
            self.assertTrue(box.steer(f"m{number}"))
        self.assertFalse(box.steer("overflow"))
        # the guide lane drains (text, meta) pairs -- meta rides the
        # steer event's structured half (the direct-answer pick)
        self.assertEqual(box.poll_steer(), ("m0", None))
        # a drain frees a slot
        self.assertTrue(box.steer("m3"))

    def test_interrupt_priority(self):
        box = run_host.ControlBox()
        box.steer("steered course", preempt=True)
        # the preempt slot is a ONE-SHOT interrupt
        self.assertEqual(box.interrupt(), ("preempt", "steered course"))
        self.assertIsNone(box.interrupt())
        box.steer("second course", preempt=True)
        box.stop()
        # STOP is sticky and outranks everything -- once set, the preempt
        # slot can never surface again (the run is ending regardless)
        self.assertEqual(box.interrupt(), ("stop", ""))
        self.assertEqual(box.interrupt(), ("stop", ""))

    def test_drain_steers(self):
        box = run_host.ControlBox()
        box.steer("a")
        box.steer("b")
        self.assertEqual(box.drain_steers(), [("a", None), ("b", None)])
        self.assertEqual(box.poll_steer(), ("", None))

    def test_handle_directives(self):
        handle = run_host.RunHandle("kw")
        handle.wrap()
        handle.control.steer("focus domestic")
        directives = handle.directives()
        self.assertIn({"action": "wrap"}, directives)
        self.assertIn({"action": "steer", "text": "focus domestic"}, directives)
        # the steer drains ONCE
        self.assertEqual(handle.directives(), [{"action": "wrap"}])


class RegisterTest(unittest.TestCase):
    """The registry's mint-and-fetch pair."""

    def test_register_fetchable(self):
        handle = run_host.register()
        try:
            self.assertIsNotNone(run_host.get(handle.key))
            self.assertTrue(handle.key)
        finally:
            run_host._HOSTS.pop(handle.key, None)  # pylint: disable=protected-access


if __name__ == "__main__":
    unittest.main()
