"""RegistryBackend against the real tool registry, with a scripted planner."""

import asyncio
import tempfile
import threading
import unittest

from gateway_fakes import until
from jarvis.gateway.backend import RegistryBackend, _action_result
from jarvis.planner.models import ModelTurn, ScriptedModel
from planner_tasks_fakes import call, make_registry


def run(turns, scenario):
    async def wrapper():
        with tempfile.TemporaryDirectory() as tempdir:
            registry, _, _ = make_registry(ScriptedModel(turns), tempdir)
            backend = RegistryBackend.create(registry)
            try:
                return await scenario(backend, registry)
            finally:
                await registry.aclose()

    return asyncio.run(wrapper())


PREPARE = ModelTurn(
    tool_calls=[
        call("prepare_send_message", app_name="WhatsApp", recipient="Paul", text="J'arrive")
    ]
)


class MissionTest(unittest.TestCase):
    def test_mission_runs_tools_and_reports_the_summary(self):
        async def scenario(backend, registry):
            started = backend.start_mission("WhatsApp est-il ouvert ?")
            outcome = await backend.wait_mission(started.mission_id)
            return started, outcome, backend.mission_progress(started.mission_id)

        started, outcome, progress = run(
            [
                ModelTurn(tool_calls=[call("is_app_running", app_name="WhatsApp")]),
                ModelTurn(text="WhatsApp est ouvert."),
            ],
            scenario,
        )

        self.assertTrue(started.ok)
        self.assertEqual(
            (outcome.state, outcome.summary, outcome.step_count),
            ("completed", "WhatsApp est ouvert.", 1),
        )
        self.assertEqual((progress.step_count, progress.current_step), (1, None))

    def test_invalid_goal_is_refused_with_jarvis_own_code(self):
        async def scenario(backend, registry):
            return backend.start_mission("x" * 501)

        result = run([], scenario)

        self.assertEqual((result.ok, result.error_code), (False, "goal_too_long"))
        self.assertTrue(result.message)

    def test_unknown_mission(self):
        async def scenario(backend, registry):
            outcome = await backend.wait_mission("inconnue")
            return (
                outcome.state,
                backend.mission_progress("inconnue"),
                backend.cancel_mission("inconnue"),
            )

        self.assertEqual(run([], scenario), ("failed", None, False))

    def test_cancelling_a_running_mission(self):
        async def scenario(backend, registry):
            started = backend.start_mission("Mission lente")
            await until(lambda: len(registry.planner_model.calls) == 1)
            requested = backend.cancel_mission(started.mission_id)
            gate.set()
            outcome = await backend.wait_mission(started.mission_id)
            return requested, outcome.state, backend.cancel_mission(started.mission_id)

        gate = threading.Event()

        def slow(messages):
            gate.wait(5)
            return ModelTurn(text="Trop tard.")

        self.assertEqual(run([slow], scenario), (True, "cancelled", False))

    def test_safe_mode_follows_the_registry(self):
        async def scenario(backend, registry):
            before = backend.safe_mode()
            registry.read_only_mode = True
            return before, backend.safe_mode()

        self.assertEqual(run([], scenario), (False, True))


class ConfirmationTest(unittest.TestCase):
    async def prepared(self, backend):
        started = backend.start_mission("Previens Paul que j'arrive")
        return await backend.wait_mission(started.mission_id)

    def test_prepared_message_cannot_be_confirmed_without_a_user_turn(self):
        async def scenario(backend, registry):
            outcome = await self.prepared(backend)
            refused = await backend.confirm(outcome.confirmation.token)
            backend.note_user_turn()
            accepted = await backend.confirm(outcome.confirmation.token)
            replay = await backend.confirm(outcome.confirmation.token)
            return outcome, refused, accepted, replay

        outcome, refused, accepted, replay = run([PREPARE], scenario)

        self.assertEqual(outcome.state, "needs_confirmation")
        self.assertEqual(
            (outcome.confirmation.app, outcome.confirmation.recipient, outcome.confirmation.text),
            ("WhatsApp", "Paul", "J'arrive"),
        )
        self.assertEqual((refused.ok, refused.error_code), (False, "confirmation_needs_user_turn"))
        self.assertTrue(accepted.ok, accepted)
        self.assertEqual((replay.ok, replay.error_code), (False, "no_pending_action"))

    def test_rejecting_discards_the_action_for_good(self):
        async def scenario(backend, registry):
            outcome = await self.prepared(backend)
            rejected = await backend.cancel_pending(outcome.confirmation.token)
            backend.note_user_turn()
            late = await backend.confirm(outcome.confirmation.token)
            return rejected, late, registry.interaction.calls

        rejected, late, typed = run([PREPARE], scenario)

        self.assertTrue(rejected.ok)
        self.assertEqual(late.error_code, "no_pending_action")
        self.assertEqual(typed, [])

    def test_unexpected_tool_result(self):
        result = _action_result("pas un dict")

        self.assertEqual((result.ok, result.error_code), (False, "invalid_result"))


if __name__ == "__main__":
    unittest.main()
