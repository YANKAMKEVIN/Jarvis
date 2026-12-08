"""Protocol mapping, event journal, attempt limiter and address discovery."""

import asyncio
import subprocess
import unittest
from unittest import mock

from jarvis.gateway import network
from jarvis.gateway.events import SUBSCRIBER_QUEUE_SIZE, EventLog
from jarvis.gateway.protocol import Confirmation, Exchange, outcome_from_task
from jarvis.gateway.ratelimit import MAX_TRACKED_KEYS, FailureLimiter
from jarvis.planner.engine import StepRecord, TaskOutcome


class OutcomeMappingTest(unittest.TestCase):
    def test_completed_mission(self):
        task = TaskOutcome("completed", "Dossier cree.", [StepRecord("create_folder", True)])

        outcome = outcome_from_task(task.to_dict())

        self.assertEqual(
            (outcome.state, outcome.summary, outcome.step_count), ("completed", "Dossier cree.", 1)
        )
        self.assertIsNone(outcome.confirmation)
        self.assertIsNone(outcome.question)

    def test_prepared_message_becomes_a_confirmation(self):
        task = TaskOutcome(
            "needs_confirmation",
            "En attente.",
            pending={
                "token": "tok1",
                "tool": "prepare_send_message",
                "target_app": "WhatsApp",
                "arguments": {"app_name": " WhatsApp ", "recipient": "Paul", "text": "J'arrive"},
            },
        )

        outcome = outcome_from_task(task.to_dict())

        self.assertEqual(outcome.state, "needs_confirmation")
        self.assertEqual(
            outcome.confirmation,
            Confirmation("tok1", "prepare_send_message", "WhatsApp", "Paul", "J'arrive"),
        )

    def test_confirmation_falls_back_to_target_app_and_tolerates_missing_arguments(self):
        outcome = outcome_from_task(
            {
                "status": "needs_confirmation",
                "summary": "x",
                "pending": {"token": "t", "tool": "prepare_send_message", "target_app": "Mail"},
            }
        )

        self.assertEqual(outcome.confirmation, Confirmation("t", "prepare_send_message", "Mail"))

    def test_confirmation_without_token_is_a_failure(self):
        outcome = outcome_from_task(
            {"status": "needs_confirmation", "summary": "x", "pending": {"tool": "y"}}
        )

        self.assertEqual(outcome.state, "failed")
        self.assertIsNone(outcome.confirmation)

    def test_clarification_carries_the_question(self):
        asked = outcome_from_task(
            {"status": "needs_clarification", "summary": "s", "pending": {"question": " Qui ? "}}
        )
        fallback = outcome_from_task({"status": "needs_clarification", "summary": "Lequel ?"})

        self.assertEqual(asked.question, "Qui ?")
        self.assertEqual(fallback.question, "Lequel ?")

    def test_unknown_statuses_are_reported_as_failed_with_the_reason(self):
        for status in ("budget_exceeded", "blocked", "nouveau", None):
            outcome = outcome_from_task({"status": status, "summary": "Budget depasse."})
            self.assertEqual((outcome.state, outcome.summary), ("failed", "Budget depasse."))

    def test_malformed_payload_does_not_crash(self):
        outcome = outcome_from_task({"status": "completed", "summary": 3, "step_count": True})

        self.assertEqual((outcome.summary, outcome.step_count), ("", 0))

    def test_exchange_wire_shape_never_exposes_the_device(self):
        exchange = Exchange("m1", "Ouvre Safari", 12.5, "dev1")
        exchange.confirmation = Confirmation("tok", "prepare_send_message")

        wire = exchange.to_wire()

        self.assertNotIn("device_id", wire)
        self.assertEqual(wire["state"], "running")
        self.assertEqual(wire["confirmation"]["token"], "tok")
        self.assertEqual(
            sorted(wire),
            [
                "confirmation",
                "created_at",
                "current_step",
                "id",
                "question",
                "reply",
                "seq",
                "state",
                "step_count",
                "text",
            ],
        )


class EventLogTest(unittest.TestCase):
    def test_events_are_numbered_and_replayable(self):
        log = EventLog()
        log.publish("a", {"n": 1})
        log.publish("b", {"n": 2})

        self.assertEqual(log.last_seq, 2)
        self.assertEqual([e.seq for e in log.since(0)], [1, 2])
        self.assertEqual(
            [e.to_wire() for e in log.since(1)], [{"seq": 2, "type": "b", "payload": {"n": 2}}]
        )
        self.assertEqual(log.since(2), [])

    def test_old_events_are_evicted_and_the_gap_is_detectable(self):
        log = EventLog(capacity=3)
        for index in range(5):
            log.publish("e", {"i": index})

        self.assertEqual([e.seq for e in log.since(0)], [3, 4, 5])
        self.assertTrue(log.truncated_before(0))
        self.assertTrue(log.truncated_before(1))
        self.assertFalse(log.truncated_before(2))
        self.assertFalse(log.truncated_before(5))
        self.assertFalse(EventLog().truncated_before(0))

    def test_subscribers_receive_live_events_until_unsubscribed(self):
        async def scenario():
            log = EventLog()
            queue = log.subscribe()
            log.publish("a", {})
            first = await queue.get()
            log.unsubscribe(queue)
            log.publish("b", {})
            return first.seq, queue.empty()

        self.assertEqual(asyncio.run(scenario()), (1, True))

    def test_a_stalled_subscriber_is_dropped_with_an_end_marker(self):
        async def scenario():
            log = EventLog()
            stalled = log.subscribe()
            healthy = log.subscribe()
            for _ in range(SUBSCRIBER_QUEUE_SIZE + 1):
                log.publish("e", {})
                healthy.get_nowait()
            items = []
            while not stalled.empty():
                items.append(stalled.get_nowait())
            log.publish("after", {})
            return items[-1], stalled.empty(), healthy.get_nowait().type

        self.assertEqual(asyncio.run(scenario()), (None, True, "after"))

    def test_close_ends_every_subscriber(self):
        async def scenario():
            log = EventLog()
            queue = log.subscribe()
            log.close()
            return await queue.get()

        self.assertIsNone(asyncio.run(scenario()))


class FailureLimiterTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.limiter = FailureLimiter(max_failures=3, window_seconds=60, clock=lambda: self.now)

    def test_blocks_after_repeated_failures_then_recovers(self):
        self.assertFalse(self.limiter.blocked("ip"))
        for _ in range(3):
            self.limiter.record_failure("ip")

        self.assertTrue(self.limiter.blocked("ip"))
        self.assertFalse(self.limiter.blocked("autre"))

        self.now = 61
        self.assertFalse(self.limiter.blocked("ip"))

    def test_failures_outside_the_window_do_not_add_up(self):
        self.limiter.record_failure("ip")
        self.limiter.record_failure("ip")
        self.now = 61
        self.limiter.record_failure("ip")

        self.assertFalse(self.limiter.blocked("ip"))

    def test_tracked_addresses_are_bounded(self):
        for index in range(MAX_TRACKED_KEYS + 10):
            self.now = float(index) / 1000
            self.limiter.record_failure(f"ip{index}")

        self.assertEqual(len(self.limiter._failures), MAX_TRACKED_KEYS)
        self.assertNotIn("ip0", self.limiter._failures)


class NetworkTest(unittest.TestCase):
    def test_tailscale_range(self):
        self.assertTrue(network.is_tailscale_address("100.101.102.103"))
        self.assertFalse(network.is_tailscale_address("192.168.1.20"))
        self.assertFalse(network.is_tailscale_address("pas une adresse"))

    def test_tailscale_address_comes_from_the_cli(self):
        with mock.patch(
            "shutil.which", side_effect=lambda name: name if name == "tailscale" else None
        ):
            found = network.tailscale_address(lambda command: "avertissement\n100.64.0.7\n")
            missing = network.tailscale_address(lambda command: "192.168.1.2\n")

            def failing(command):
                raise subprocess.TimeoutExpired(command, 5)

            broken = network.tailscale_address(failing)

        self.assertEqual((found, missing, broken), ("100.64.0.7", None, None))

    def test_without_tailscale_installed(self):
        with mock.patch("shutil.which", return_value=None):
            self.assertIsNone(network.tailscale_address())

    def test_run_returns_stdout(self):
        self.assertEqual(network._run(["echo", "100.64.0.1"]).strip(), "100.64.0.1")

    def test_lan_address_is_not_loopback(self):
        address = network.lan_address()

        self.assertTrue(address is None or not address.startswith("127."))

    def test_lan_address_without_network(self):
        with mock.patch("socket.socket") as factory:
            factory.return_value.connect.side_effect = OSError()
            self.assertIsNone(network.lan_address())
            factory.return_value.close.assert_called_once()

    def test_hosts_put_tailscale_first_without_duplicates(self):
        self.assertEqual(
            network.reachable_hosts(lambda: "192.168.1.20", lambda: "100.64.0.7"),
            ["100.64.0.7", "192.168.1.20"],
        )
        self.assertEqual(network.reachable_hosts(lambda: "10.0.0.1", lambda: None), ["10.0.0.1"])
        self.assertEqual(
            network.reachable_hosts(lambda: "10.0.0.1", lambda: "10.0.0.1"), ["10.0.0.1"]
        )
        self.assertEqual(network.reachable_hosts(lambda: None, lambda: None), [])


class AddressBookTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.lookups = 0
        self.hosts = ["100.64.0.7", "192.168.1.15"]

    def lookup(self):
        self.lookups += 1
        return list(self.hosts)

    def book(self):
        return network.AddressBook(lookup=self.lookup, ttl_seconds=60.0, clock=lambda: self.now)

    def test_looks_up_once_per_minute(self):
        book = self.book()

        async def scenario():
            first = await book.current()
            self.now = 59.0
            self.hosts = ["100.64.0.7", "192.168.1.124"]
            cached = await book.current()
            self.now = 60.0
            fresh = await book.current()
            return first, cached, fresh

        first, cached, fresh = asyncio.run(scenario())
        self.assertEqual(first, ["100.64.0.7", "192.168.1.15"])
        self.assertEqual(cached, first)
        self.assertEqual(fresh, ["100.64.0.7", "192.168.1.124"])
        self.assertEqual(self.lookups, 2)

    def test_callers_get_their_own_copy(self):
        book = self.book()

        async def scenario():
            (await book.current()).clear()
            return await book.current()

        self.assertEqual(asyncio.run(scenario()), ["100.64.0.7", "192.168.1.15"])


if __name__ == "__main__":
    unittest.main()
