"""Planner tasks: registry task tools and procedure tool."""

import asyncio
import tempfile
import unittest

from jarvis.planner import ModelTurn, ScriptedModel, TaskOutcome
from jarvis.planner.engine import StepRecord
from planner_tasks_fakes import (
    RecordingApps,
    RecordingInteraction,
    call,
    make_registry,
)


class RegistryTaskToolsTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tempdir.cleanup()

    def test_task_tools_are_exposed(self):
        _, tools, _ = make_registry(ScriptedModel([]), self.tempdir.name)

        for name in ("run_task", "task_status", "cancel_task"):
            self.assertIn(name, tools)
        self.assertIn("TACHE LONGUE", tools["run_task"].info.description)

    def test_run_task_uses_registry_tools_and_announces(self):
        apps = RecordingApps()
        model = ScriptedModel(
            [
                ModelTurn(tool_calls=[call("is_app_running", app_name="Safari")]),
                ModelTurn(text="Safari tourne."),
            ]
        )
        registry, tools, memory = make_registry(model, self.tempdir.name, apps=apps)
        spoken = []

        async def notifier(instructions):
            spoken.append(instructions)

        registry.set_task_notifier(notifier)

        async def scenario():
            started = await tools["run_task"]("Verifie si Safari tourne")
            await registry.tasks.wait()
            return started

        started = asyncio.run(scenario())

        self.assertTrue(started["task_started"])
        self.assertEqual(apps.calls, ["Safari"])
        self.assertEqual(len(spoken), 1)
        self.assertIn("Safari tourne.", spoken[0])
        journal = [e.tool for e in memory.store.recent_episodes()]
        self.assertIn("task_completed", journal)
        self.assertIn("run_task", journal)

    def test_message_prepared_by_a_task_is_confirmable_by_voice(self):
        interaction = RecordingInteraction()
        model = ScriptedModel(
            [
                ModelTurn(
                    tool_calls=[
                        call(
                            "prepare_send_message",
                            app_name="WhatsApp",
                            text="J'arrive",
                            recipient="Paul",
                        )
                    ]
                ),
            ]
        )
        registry, tools, _ = make_registry(model, self.tempdir.name, interaction=interaction)
        spoken = []

        async def notifier(instructions):
            spoken.append(instructions)

        registry.set_task_notifier(notifier)

        async def scenario():
            await tools["run_task"]("Previens Paul que j'arrive")
            outcome = await registry.tasks.wait()
            self.assertEqual(interaction.calls, [])  # nothing sent by the task
            registry.note_user_turn()  # the user answers the announcement
            confirmed = await tools["confirm_action"](outcome.pending["token"])
            return outcome, confirmed

        outcome, confirmed = asyncio.run(scenario())

        self.assertEqual(outcome.status, "needs_confirmation")
        self.assertIn(outcome.pending["token"], spoken[0])
        self.assertTrue(confirmed["ok"])
        self.assertEqual(interaction.calls[0][:2], ("WhatsApp", "J'arrive"))

    def test_status_and_cancel_tools(self):
        _, tools, _ = make_registry(ScriptedModel([]), self.tempdir.name)

        async def scenario():
            return await tools["task_status"](), await tools["cancel_task"]()

        status, cancel = asyncio.run(scenario())

        self.assertFalse(status["running"])
        self.assertFalse(cancel["cancel_requested"])


class ProcedureToolTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tempdir.cleanup()

    def build(self, model=None):
        model = model or ScriptedModel([ModelTurn(text="ok")])
        registry, tools, memory = make_registry(model, self.tempdir.name)
        return registry, tools, memory

    def test_save_task_procedure_learns_last_task(self):
        registry, tools, memory = self.build()
        registry.tasks._goal = "préparer réunion"
        registry.tasks._outcome = TaskOutcome(
            "completed",
            "ok",
            steps=[
                StepRecord("open_app", True),
                StepRecord("browse_open_url", True),
            ],
        )

        result = asyncio.run(tools["save_task_procedure"]("préparer réunion"))

        self.assertTrue(result["ok"])
        got = memory.get_procedure("preparer reunion")
        self.assertEqual(
            [s["tool"] for s in got.data["procedure"]["steps"]],
            ["open_app", "browse_open_url"],
        )

    def test_save_without_completed_task_refuses(self):
        _registry, tools, memory = self.build()

        result = asyncio.run(tools["save_task_procedure"]("vide"))

        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "no_completed_task")

    def test_run_procedure_seeds_task_with_skeleton(self):
        registry, tools, memory = self.build(ScriptedModel([ModelTurn(text="ok")]))
        memory.save_procedure(
            "préparer réunion",
            [
                {"tool": "open_app", "target": None},
                {"tool": "browse_open_url", "target": None},
            ],
            source="user",
        )

        async def scenario():
            started = await tools["run_procedure"]("préparer réunion")
            await registry.tasks.wait()
            return started

        started = asyncio.run(scenario())

        self.assertTrue(started["task_started"])
        # Multi-mission model: the goal lives on the started mission, read via
        # status(task_id), not the manager's legacy single _goal.
        goal = registry.tasks.status(started["task_id"])["goal"]
        self.assertIn("open_app", goal)
        self.assertIn("browse_open_url", goal)

    def test_run_unknown_procedure_refuses_without_starting(self):
        registry, tools, _memory = self.build()

        result = asyncio.run(tools["run_procedure"]("inconnue"))

        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "memory_not_found")
        self.assertFalse(registry.tasks.running)


if __name__ == "__main__":
    unittest.main()
