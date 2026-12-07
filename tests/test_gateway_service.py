"""GatewayService: requests become missions; confirmations need the owner."""

import asyncio
import unittest

from gateway_fakes import FakeBackend, settle
from jarvis.gateway.protocol import ActionResult, Confirmation, Outcome, Progress
from jarvis.gateway.service import MAX_EXCHANGES, GatewayError, GatewayService

CONFIRM = Outcome(
    "needs_confirmation",
    "Message prepare.",
    1,
    confirmation=Confirmation("tok1", "prepare_send_message", "WhatsApp", "Paul", "J'arrive"),
)


def run(scenario):
    async def wrapper():
        backend = FakeBackend()
        service = GatewayService(backend, clock=lambda: 42.0, progress_interval=0.01)
        try:
            return await scenario(service, backend)
        finally:
            await service.aclose()

    return asyncio.run(wrapper())


def states(service):
    return [(e.payload["id"], e.payload["state"]) for e in service.events.since(0)]


class SendTest(unittest.TestCase):
    def test_request_starts_a_mission_and_counts_as_a_user_turn(self):
        async def scenario(service, backend):
            exchange = service.send("dev1", "  Ouvre Safari  ")
            return exchange, backend.goals, backend.user_turns, states(service)

        exchange, goals, turns, published = run(scenario)

        self.assertEqual(goals, ["Ouvre Safari"])
        self.assertEqual(turns, 1)
        self.assertEqual(
            (exchange.id, exchange.text, exchange.state, exchange.created_at, exchange.device_id),
            ("m1", "Ouvre Safari", "running", 42.0, "dev1"),
        )
        self.assertEqual(published, [("m1", "running")])

    def test_result_is_published_when_the_mission_ends(self):
        async def scenario(service, backend):
            exchange = service.send("dev1", "Ouvre Safari")
            backend.finish("m1", Outcome("completed", "Safari est ouvert.", 2))
            await settle()
            return exchange, states(service), service.status()

        exchange, published, status = run(scenario)

        self.assertEqual(
            (exchange.state, exchange.reply, exchange.step_count),
            ("completed", "Safari est ouvert.", 2),
        )
        self.assertEqual(published, [("m1", "running"), ("m1", "completed")])
        self.assertEqual(status, {"safe_mode": False, "running": 0, "last_seq": 2})

    def test_each_exchange_carries_the_number_of_its_last_event(self):
        async def scenario(service, backend):
            first = service.send("dev1", "Un")
            second = service.send("dev1", "Deux")
            backend.finish("m1", Outcome("completed", "Fait."))
            await settle()
            payloads = [(e.seq, e.payload["id"], e.payload["seq"]) for e in service.events.since(0)]
            return first.seq, second.seq, payloads

        first, second, payloads = run(scenario)

        self.assertEqual((first, second), (3, 2))
        self.assertEqual(payloads, [(1, "m1", 1), (2, "m2", 2), (3, "m1", 3)])

    def test_invalid_text_is_refused_before_touching_jarvis(self):
        async def scenario(service, backend):
            codes = []
            for text in ("", "   ", None, 12, "x" * 501):
                with self.assertRaises(GatewayError) as caught:
                    service.send("dev1", text)
                codes.append(caught.exception.code)
            return codes, backend.goals, backend.user_turns

        codes, goals, turns = run(scenario)

        self.assertEqual(codes, ["empty_text"] * 4 + ["text_too_long"])
        self.assertEqual((goals, turns), ([], 0))

    def test_refusal_from_jarvis_is_reported(self):
        async def scenario(service, backend):
            backend.start_error = "task_queue_full"
            with self.assertRaises(GatewayError) as caught:
                service.send("dev1", "Encore une")
            return caught.exception, service.exchanges()

        error, exchanges = run(scenario)

        self.assertEqual((error.code, error.status), ("task_queue_full", 409))
        self.assertEqual(exchanges, [])

    def test_progress_is_published_only_when_it_changes(self):
        async def scenario(service, backend):
            service.send("dev1", "Range mes fichiers")
            await asyncio.sleep(0.03)
            backend.progress["m1"] = Progress(1, "list_files")
            await asyncio.sleep(0.05)
            return [
                (e.payload["step_count"], e.payload["current_step"])
                for e in service.events.since(0)
            ]

        self.assertEqual(run(scenario), [(0, None), (1, "list_files")])

    def test_internal_error_ends_the_exchange_as_failed(self):
        async def scenario(service, backend):
            exchange = service.send("dev1", "Plante")
            backend.crash("m1")
            await settle()
            return exchange.state, exchange.reply

        self.assertEqual(run(scenario), ("failed", "Erreur interne de Jarvis."))

    def test_history_is_bounded(self):
        async def scenario(service, backend):
            for index in range(MAX_EXCHANGES + 3):
                service.send("dev1", f"Demande {index}")
            return [e.id for e in service.exchanges()]

        ids = run(scenario)

        self.assertEqual(len(ids), MAX_EXCHANGES)
        self.assertEqual(ids[0], "m4")

    def test_unknown_exchange(self):
        async def scenario(service, backend):
            with self.assertRaises(GatewayError) as caught:
                service.exchange("inconnu")
            return caught.exception.status

        self.assertEqual(run(scenario), 404)

    def test_safe_mode_is_visible_in_status(self):
        async def scenario(service, backend):
            backend.read_only = True
            service.send("dev1", "Lis mes notes")
            return service.status()

        self.assertEqual(run(scenario), {"safe_mode": True, "running": 1, "last_seq": 1})


class CancelTest(unittest.TestCase):
    def test_running_request_can_be_cancelled(self):
        async def scenario(service, backend):
            exchange = service.send("dev1", "Longue mission")
            service.cancel("m1")
            await settle()
            return exchange.state, backend.cancelled

        self.assertEqual(run(scenario), ("cancelled", ["m1"]))

    def test_finished_request_cannot_be_cancelled(self):
        async def scenario(service, backend):
            service.send("dev1", "Courte")
            backend.finish("m1", Outcome("completed", "Fait."))
            await settle()
            with self.assertRaises(GatewayError) as caught:
                service.cancel("m1")
            return caught.exception.code, backend.cancelled

        self.assertEqual(run(scenario), ("not_running", []))


class ConfirmationTest(unittest.TestCase):
    async def prepared(self, service, backend):
        exchange = service.send("dev1", "Previens Paul que j'arrive")
        backend.finish("m1", CONFIRM)
        await settle()
        return exchange

    def test_prepared_action_waits_for_the_owner(self):
        async def scenario(service, backend):
            exchange = await self.prepared(service, backend)
            return exchange.state, exchange.confirmation, backend.confirmed

        state, confirmation, confirmed = run(scenario)

        self.assertEqual(state, "needs_confirmation")
        self.assertEqual(confirmation.recipient, "Paul")
        self.assertEqual(confirmed, [])

    def test_confirming_records_a_user_turn_then_runs_the_action(self):
        async def scenario(service, backend):
            exchange = await self.prepared(service, backend)
            turns_before = backend.user_turns
            await service.decide("m1", confirm=True)
            return exchange, backend.confirmed, turns_before, states(service)[-1]

        exchange, confirmed, turns_before, last = run(scenario)

        self.assertEqual(confirmed, [("tok1", turns_before + 1)])
        self.assertEqual((exchange.state, exchange.reply), ("completed", "Message envoye."))
        self.assertIsNone(exchange.confirmation)
        self.assertEqual(last, ("m1", "completed"))

    def test_rejecting_discards_the_action_without_running_it(self):
        async def scenario(service, backend):
            exchange = await self.prepared(service, backend)
            await service.decide("m1", confirm=False)
            return exchange.state, exchange.reply, backend.confirmed, backend.rejected

        self.assertEqual(
            run(scenario),
            ("cancelled", "Action annulee, rien n'a ete envoye.", [], ["tok1"]),
        )

    def test_double_tap_runs_the_action_once(self):
        async def scenario(service, backend):
            await self.prepared(service, backend)
            results = await asyncio.gather(
                service.decide("m1", confirm=True),
                service.decide("m1", confirm=True),
                return_exceptions=True,
            )
            return results, backend.confirmed

        results, confirmed = run(scenario)

        self.assertEqual(len(confirmed), 1)
        errors = [r for r in results if isinstance(r, GatewayError)]
        self.assertEqual([e.code for e in errors], ["no_pending_action"])

    def test_failed_execution_is_reported(self):
        async def scenario(service, backend):
            exchange = await self.prepared(service, backend)
            backend.confirm_result = ActionResult(False, "Action expiree.", "no_pending_action")
            await service.decide("m1", confirm=True)
            return exchange.state, exchange.reply

        self.assertEqual(run(scenario), ("failed", "Action expiree."))

    def test_nothing_to_confirm_on_a_plain_request(self):
        async def scenario(service, backend):
            service.send("dev1", "Ouvre Safari")
            with self.assertRaises(GatewayError) as caught:
                await service.decide("m1", confirm=True)
            return caught.exception.code, backend.confirmed

        self.assertEqual(run(scenario), ("no_pending_action", []))


class ClarificationTest(unittest.TestCase):
    def test_answer_relaunches_the_request_with_the_precision(self):
        async def scenario(service, backend):
            first = service.send("dev1", "Previens Paul")
            backend.finish(
                "m1", Outcome("needs_clarification", "Quel Paul ?", question="Quel Paul ?")
            )
            await settle()
            question = first.question
            second = service.answer("dev1", "m1", "Paul Martin")
            return question, first, second, backend.goals

        question, first, second, goals = run(scenario)

        self.assertEqual(question, "Quel Paul ?")
        self.assertEqual(goals[1], "Previens Paul (precision : Paul Martin)")
        self.assertEqual((first.state, first.question), ("completed", None))
        self.assertEqual((second.id, second.state), ("m2", "running"))

    def test_long_request_is_shortened_to_keep_the_precision(self):
        async def scenario(service, backend):
            service.send("dev1", "x" * 500)
            backend.finish("m1", Outcome("needs_clarification", "?", question="?"))
            await settle()
            service.answer("dev1", "m1", "oui")
            return backend.goals[1]

        goal = run(scenario)

        self.assertEqual(len(goal), 500)
        self.assertTrue(goal.endswith(" (precision : oui)"))

    def test_answer_without_question_is_refused(self):
        async def scenario(service, backend):
            service.send("dev1", "Ouvre Safari")
            with self.assertRaises(GatewayError) as caught:
                service.answer("dev1", "m1", "oui")
            return caught.exception.code, len(backend.goals)

        self.assertEqual(run(scenario), ("no_question_pending", 1))


if __name__ == "__main__":
    unittest.main()
