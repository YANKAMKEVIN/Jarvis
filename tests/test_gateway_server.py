"""HTTP surface: authentication, pairing, requests, confirmations, events."""

import asyncio
import tempfile
import unittest
from pathlib import Path

from gateway_fakes import Harness, settle
from jarvis.gateway.devices import MAX_DEVICES
from jarvis.gateway.events import EventLog
from jarvis.gateway.network import AddressBook
from jarvis.gateway.protocol import Confirmation, Outcome
from jarvis.gateway.ratelimit import FailureLimiter

CONFIRM = Outcome(
    "needs_confirmation",
    "Message prepare.",
    1,
    confirmation=Confirmation("tok1", "prepare_send_message", "WhatsApp", "Paul", "J'arrive"),
)


def run(scenario, **kwargs):
    async def wrapper():
        with tempfile.TemporaryDirectory() as tempdir:
            async with Harness(Path(tempdir), **kwargs) as harness:
                return await scenario(harness)

    return asyncio.run(wrapper())


class AuthenticationTest(unittest.TestCase):
    def test_hello_is_public_and_reveals_nothing_private(self):
        async def scenario(h):
            return await h.call("GET", "/v1/hello", headers={})

        self.assertEqual(run(scenario), (200, {"protocol": 1, "name": "Mac de test"}))

    def test_hello_tells_a_paired_phone_where_the_mac_is_now(self):
        addresses = AddressBook(lookup=lambda: ["100.64.0.7", "192.168.1.124"])

        async def scenario(h):
            return await h.call("GET", "/v1/hello")

        status, body = run(scenario, addresses=addresses)
        self.assertEqual(status, 200)
        self.assertEqual(body["hosts"], ["100.64.0.7", "192.168.1.124"])

    def test_hello_keeps_the_addresses_from_an_unknown_token(self):
        addresses = AddressBook(lookup=lambda: ["100.64.0.7"])

        async def scenario(h):
            return await h.call("GET", "/v1/hello", headers={"Authorization": "Bearer inconnu"})

        self.assertEqual(
            run(scenario, addresses=addresses), (200, {"protocol": 1, "name": "Mac de test"})
        )

    def test_every_other_route_requires_a_paired_device(self):
        async def scenario(h):
            results = []
            for method, path in (
                ("GET", "/v1/status"),
                ("GET", "/v1/exchanges"),
                ("POST", "/v1/exchanges"),
                ("GET", "/v1/exchanges/m1"),
                ("POST", "/v1/exchanges/m1/confirm"),
                ("GET", "/v1/events"),
                ("DELETE", "/v1/device"),
                ("GET", "/v1/inconnu"),
            ):
                for headers in ({}, {"Authorization": "Bearer faux"}, {"Authorization": h.token}):
                    status, body = await h.call(method, path, {"text": "x"}, headers=headers)
                    results.append((status, body["error"]["code"]))
            return results, h.backend.goals

        results, goals = run(scenario, limiter=FailureLimiter(max_failures=1000))

        self.assertEqual(set(results), {(401, "unauthorized")})
        self.assertEqual(goals, [])

    def test_repeated_bad_tokens_are_slowed_down_even_with_a_good_one_after(self):
        async def scenario(h):
            for _ in range(3):
                await h.call("GET", "/v1/status", headers={"Authorization": "Bearer faux"})
            return await h.call("GET", "/v1/status")

        status, body = run(scenario, limiter=FailureLimiter(max_failures=3))

        self.assertEqual((status, body["error"]["code"]), (429, "too_many_attempts"))

    def test_status(self):
        async def scenario(h):
            return await h.call("GET", "/v1/status")

        self.assertEqual(
            run(scenario),
            (
                200,
                {
                    "safe_mode": False,
                    "running": 0,
                    "last_seq": 0,
                    "protocol": 1,
                    "name": "Mac de test",
                },
            ),
        )

    def test_unknown_route_for_a_paired_device(self):
        async def scenario(h):
            return await h.call("GET", "/v1/inconnu")

        status, body = run(scenario)

        self.assertEqual((status, body["error"]["code"]), (404, "http_error"))


class PairingTest(unittest.TestCase):
    def test_pairing_with_the_code_yields_a_working_token(self):
        async def scenario(h):
            code = h.pairing.issue()
            status, body = await h.call(
                "POST", "/v1/pair", {"code": code, "device_name": "Galaxy S24"}, headers={}
            )
            again, _ = await h.call("POST", "/v1/pair", {"code": code}, headers={})
            check, _ = await h.call(
                "GET", "/v1/status", headers={"Authorization": f"Bearer {body['token']}"}
            )
            return status, body, again, check, [d.name for d in h.devices.list()]

        status, body, again, check, names = run(scenario)

        self.assertEqual((status, again, check), (200, 403, 200))
        self.assertEqual(body["device"]["name"], "Galaxy S24")
        self.assertEqual((body["protocol"], body["name"]), (1, "Mac de test"))
        self.assertNotIn("token_sha256", body["device"])
        self.assertEqual(names, ["Telephone de test", "Galaxy S24"])

    def test_wrong_codes_are_refused_and_counted(self):
        async def scenario(h):
            h.pairing.issue()
            first = await h.call("POST", "/v1/pair", {"code": "faux"}, headers={})
            second = await h.call("POST", "/v1/pair", {"code": "faux"}, headers={})
            third = await h.call("POST", "/v1/pair", {"code": "faux"}, headers={})
            return first[1]["error"]["code"], second[0], third[0], len(h.devices.list())

        self.assertEqual(
            run(scenario, limiter=FailureLimiter(max_failures=2)), ("invalid_code", 403, 429, 1)
        )

    def test_malformed_bodies(self):
        async def scenario(h):
            results = []
            for data in ("pas du json", "[1]", b"\xff\xfe"):
                response = await h.client.post("/v1/pair", data=data)
                results.append((response.status, (await response.json())["error"]["code"]))
            big = await h.client.post("/v1/pair", data="x" * 20000)
            return results, big.status

        results, big = run(scenario)

        self.assertEqual(results, [(400, "invalid_json")] * 3)
        self.assertEqual(big, 413)

    def test_device_limit(self):
        async def scenario(h):
            for index in range(MAX_DEVICES - 1):
                h.devices.add(f"D{index}")
            code = h.pairing.issue()
            return await h.call("POST", "/v1/pair", {"code": code}, headers={})

        status, body = run(scenario)

        self.assertEqual((status, body["error"]["code"]), (409, "too_many_devices"))

    def test_a_phone_can_unpair_itself(self):
        async def scenario(h):
            first = await h.call("DELETE", "/v1/device")
            second = await h.call("GET", "/v1/status")
            return first, second[0]

        self.assertEqual(run(scenario), ((200, {"ok": True}), 401))


class ExchangeTest(unittest.TestCase):
    def test_request_lifecycle(self):
        async def scenario(h):
            created = await h.call("POST", "/v1/exchanges", {"text": "Ouvre Safari"})
            h.backend.finish("m1", Outcome("completed", "Safari est ouvert.", 1))
            await settle()
            fetched = await h.call("GET", "/v1/exchanges/m1")
            listed = await h.call("GET", "/v1/exchanges")
            return created, fetched, listed

        created, fetched, listed = run(scenario)

        self.assertEqual(
            (created[0], created[1]["state"], created[1]["id"]), (201, "running", "m1")
        )
        self.assertEqual(
            (fetched[1]["state"], fetched[1]["reply"]), ("completed", "Safari est ouvert.")
        )
        self.assertEqual(listed[1]["last_seq"], 2)
        self.assertEqual([e["id"] for e in listed[1]["exchanges"]], ["m1"])

    def test_errors_carry_a_code_and_status(self):
        async def scenario(h):
            empty = await h.call("POST", "/v1/exchanges", {"text": " "})
            missing = await h.call("GET", "/v1/exchanges/inconnu")
            h.backend.start_error = "task_queue_full"
            full = await h.call("POST", "/v1/exchanges", {"text": "Encore"})
            return [(s, b["error"]["code"]) for s, b in (empty, missing, full)]

        self.assertEqual(
            run(scenario),
            [(400, "empty_text"), (404, "exchange_not_found"), (409, "task_queue_full")],
        )

    def test_cancel(self):
        async def scenario(h):
            await h.call("POST", "/v1/exchanges", {"text": "Longue mission"})
            cancelled = await h.call("POST", "/v1/exchanges/m1/cancel")
            await settle()
            after = await h.call("GET", "/v1/exchanges/m1")
            again = await h.call("POST", "/v1/exchanges/m1/cancel")
            return cancelled[0], after[1]["state"], again[1]["error"]["code"]

        self.assertEqual(run(scenario), (200, "cancelled", "not_running"))

    def test_confirm_and_reject(self):
        async def scenario(h):
            for mission in ("m1", "m2"):
                await h.call("POST", "/v1/exchanges", {"text": "Previens Paul"})
                h.backend.finish(mission, CONFIRM)
            await settle()
            waiting = await h.call("GET", "/v1/exchanges/m1")
            confirmed = await h.call("POST", "/v1/exchanges/m1/confirm")
            rejected = await h.call("POST", "/v1/exchanges/m2/reject")
            twice = await h.call("POST", "/v1/exchanges/m1/confirm")
            return waiting[1], confirmed[1], rejected[1], twice, h.backend

        waiting, confirmed, rejected, twice, backend = run(scenario)

        self.assertEqual(
            waiting["confirmation"],
            {
                "token": "tok1",
                "tool": "prepare_send_message",
                "app": "WhatsApp",
                "recipient": "Paul",
                "text": "J'arrive",
            },
        )
        self.assertEqual((confirmed["state"], confirmed["reply"]), ("completed", "Message envoye."))
        self.assertEqual(rejected["state"], "cancelled")
        self.assertEqual((twice[0], twice[1]["error"]["code"]), (409, "no_pending_action"))
        self.assertEqual(len(backend.confirmed), 1)
        self.assertEqual(backend.rejected, ["tok1"])

    def test_answer_a_question(self):
        async def scenario(h):
            await h.call("POST", "/v1/exchanges", {"text": "Previens Paul"})
            h.backend.finish(
                "m1", Outcome("needs_clarification", "Quel Paul ?", question="Quel Paul ?")
            )
            await settle()
            answered = await h.call("POST", "/v1/exchanges/m1/answer", {"text": "Paul Martin"})
            return answered, h.backend.goals

        answered, goals = run(scenario)

        self.assertEqual((answered[0], answered[1]["id"]), (201, "m2"))
        self.assertEqual(goals[1], "Previens Paul (precision : Paul Martin)")


class EventStreamTest(unittest.TestCase):
    def test_backlog_then_live_events_without_duplicates(self):
        async def scenario(h):
            await h.call("POST", "/v1/exchanges", {"text": "Un"})
            socket = await h.client.ws_connect("/v1/events?since=0", headers=h.auth)
            backlog = await socket.receive_json(timeout=2)
            h.backend.finish("m1", Outcome("completed", "Fait."))
            live = await socket.receive_json(timeout=2)
            await socket.close()
            return backlog, live

        backlog, live = run(scenario)

        self.assertEqual(
            (backlog["seq"], backlog["type"], backlog["payload"]["state"]),
            (1, "exchange", "running"),
        )
        self.assertEqual((live["seq"], live["payload"]["state"]), (2, "completed"))

    def test_reconnecting_resumes_after_the_last_seen_event(self):
        async def scenario(h):
            await h.call("POST", "/v1/exchanges", {"text": "Un"})
            await h.call("POST", "/v1/exchanges", {"text": "Deux"})
            socket = await h.client.ws_connect("/v1/events?since=1", headers=h.auth)
            event = await socket.receive_json(timeout=2)
            await socket.close()
            return event["seq"], event["payload"]["id"]

        self.assertEqual(run(scenario), (2, "m2"))

    def test_a_phone_that_lagged_too_far_or_restarted_is_told_to_resync(self):
        async def scenario(h):
            h.service.events = EventLog(capacity=2)
            for text in ("Un", "Deux", "Trois"):
                await h.call("POST", "/v1/exchanges", {"text": text})
            lagging = await h.client.ws_connect("/v1/events?since=0", headers=h.auth)
            first = await lagging.receive_json(timeout=2)
            await lagging.close()
            ahead = await h.client.ws_connect("/v1/events?since=99", headers=h.auth)
            second = await ahead.receive_json(timeout=2)
            await ahead.close()
            return first, second

        first, second = run(scenario)

        self.assertEqual(first, {"type": "resync", "last_seq": 3})
        self.assertEqual(second, {"type": "resync", "last_seq": 3})

    def test_invalid_since(self):
        async def scenario(h):
            return await h.call("GET", "/v1/events?since=abc")

        status, body = run(scenario)

        self.assertEqual((status, body["error"]["code"]), (400, "invalid_since"))

    def test_stream_ends_cleanly_when_the_gateway_stops(self):
        async def scenario(h):
            socket = await h.client.ws_connect("/v1/events", headers=h.auth)
            await settle()
            h.service.events.close()
            message = await socket.receive(timeout=2)
            return message.type.name

        self.assertIn(run(scenario), ("CLOSE", "CLOSED", "CLOSING"))

    def test_client_disconnect_releases_the_subscription(self):
        async def scenario(h):
            socket = await h.client.ws_connect("/v1/events", headers=h.auth)
            await settle()
            subscribed = len(h.service.events._subscribers)
            await socket.close()
            for _ in range(50):
                if not h.service.events._subscribers:
                    break
                await asyncio.sleep(0.01)
            return subscribed, len(h.service.events._subscribers)

        self.assertEqual(run(scenario), (1, 0))


if __name__ == "__main__":
    unittest.main()
