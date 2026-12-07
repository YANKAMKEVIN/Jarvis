"""Demonstration backend: every exchange state, with the real confirmation rule."""

import asyncio
import unittest

from jarvis.gateway.demo import DemoBackend
from jarvis.gateway.service import GatewayService


def run(scenario):
    async def wrapper():
        backend = DemoBackend(step_seconds=0.01)
        service = GatewayService(backend, progress_interval=0.005)
        try:
            return await scenario(service, backend)
        finally:
            await service.aclose()

    return asyncio.run(wrapper())


async def finished(service, exchange):
    for _ in range(500):
        if exchange.state != "running":
            return exchange
        await asyncio.sleep(0.01)
    raise AssertionError("la demande ne se termine pas")


class DemoBackendTest(unittest.TestCase):
    def test_ordinary_request_completes_with_visible_steps(self):
        async def scenario(service, backend):
            exchange = await finished(service, service.send("dev", "Ouvre Safari"))
            steps = {e.payload["current_step"] for e in service.events.since(0)}
            return exchange, steps

        exchange, steps = run(scenario)

        self.assertEqual(
            (exchange.state, exchange.reply, exchange.step_count),
            ("completed", "C'est fait : Ouvre Safari", 3),
        )
        self.assertTrue(steps & {"recall", "open_app", "find_ui_elements"})

    def test_message_is_prepared_then_confirmed_by_the_owner_only(self):
        async def scenario(service, backend):
            exchange = await finished(service, service.send("dev", "Préviens Paul que j'arrive"))
            pending = exchange.confirmation
            alone = await backend.confirm(pending.token)
            await service.decide(exchange.id, confirm=True)
            replay = await backend.confirm(pending.token)
            return pending, alone, exchange, replay

        pending, alone, exchange, replay = run(scenario)

        self.assertEqual((pending.app, pending.recipient), ("WhatsApp", "Paul"))
        self.assertEqual(alone.error_code, "confirmation_needs_user_turn")
        self.assertEqual(exchange.state, "completed")
        self.assertIn("rien n'est parti", exchange.reply)
        self.assertEqual(replay.error_code, "no_pending_action")

    def test_prepared_message_can_be_rejected(self):
        async def scenario(service, backend):
            exchange = await finished(service, service.send("dev", "Envoie un message à Paul"))
            token = exchange.confirmation.token
            await service.decide(exchange.id, confirm=False)
            backend.note_user_turn()
            return exchange.state, (await backend.confirm(token)).error_code

        self.assertEqual(run(scenario), ("cancelled", "no_pending_action"))

    def test_question_then_answer(self):
        async def scenario(service, backend):
            first = await finished(service, service.send("dev", "Rappelle-moi d'appeler Paul"))
            question = first.question
            second = await finished(service, service.answer("dev", first.id, "18 h"))
            return question, second.state

        question, state = run(scenario)

        self.assertEqual(question, "À quelle heure dois-je te le rappeler ?")
        self.assertEqual(state, "needs_clarification")

    def test_failure(self):
        async def scenario(service, backend):
            exchange = await finished(service, service.send("dev", "Plante s'il te plaît"))
            return exchange.state, exchange.reply

        state, reply = run(scenario)

        self.assertEqual(state, "failed")
        self.assertIn("démonstration", reply)

    def test_long_request_runs_until_cancelled(self):
        async def scenario(service, backend):
            exchange = service.send("dev", "Attends")
            await asyncio.sleep(0.05)
            still_running = exchange.state
            service.cancel(exchange.id)
            await finished(service, exchange)
            return still_running, exchange.state, backend.cancel_mission(exchange.id)

        self.assertEqual(run(scenario), ("running", "cancelled", False))

    def test_unknown_mission_and_safe_mode(self):
        async def scenario(service, backend):
            outcome = await backend.wait_mission("inconnue")
            return (
                outcome.state,
                backend.mission_progress("inconnue"),
                backend.cancel_mission("inconnue"),
                backend.safe_mode(),
            )

        self.assertEqual(run(scenario), ("failed", None, False, False))


if __name__ == "__main__":
    unittest.main()
