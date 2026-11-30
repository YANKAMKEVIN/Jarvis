"""Planner tasks: task manager and announcements."""

import asyncio
import tempfile
import threading
import unittest
from pathlib import Path

from jarvis.capabilities.memory import MemoryCapability
from jarvis.live import agent
from jarvis.live.registry import create_live_registry
from jarvis.memory.store import MemoryStore
from jarvis.planner import ModelTurn, PlannerEngine, ScriptedModel, TaskOutcome
from jarvis.planner.engine import StepRecord
from jarvis.planner.tasks import TaskManager, announcement_for
from planner_tasks_fakes import (
    FakeAgentBase,
    FakeSession,
    call,
)


class TaskManagerTest(unittest.TestCase):
    def make_manager(self, turns, finished=None):
        self.finished = finished if finished is not None else []

        async def on_finished(goal, outcome):
            self.finished.append((goal, outcome))

        return TaskManager(
            lambda: PlannerEngine(ScriptedModel(turns), []),
            on_finished=on_finished,
        )

    def test_start_returns_immediately_then_announces(self):
        manager = self.make_manager([ModelTurn(text="Fait.")])

        async def scenario():
            started = manager.start("Fais quelque chose")
            self.assertTrue(manager.running or manager._task is not None)
            outcome = await manager.wait()
            return started, outcome

        started, outcome = asyncio.run(scenario())

        self.assertTrue(started["task_started"])
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(self.finished[0][0], "Fais quelque chose")
        self.assertEqual(manager.status()["last_task"]["summary"], "Fait.")

    def test_second_desktop_mission_is_queued_and_status_lists_both(self):
        release = threading.Event()

        def blocking(messages):
            release.wait(5)
            return ModelTurn(text="fini")

        manager = self.make_manager([blocking])

        async def scenario():
            manager.start("tache 1")
            await asyncio.sleep(0.05)
            second = manager.start("tache 2")
            status = manager.status()
            release.set()
            await manager.wait()
            return second, status

        second, status = asyncio.run(scenario())

        self.assertTrue(second["task_started"])
        self.assertEqual(len(status["tasks"]), 2)
        self.assertTrue(status["running"])
        self.assertEqual(status["tasks"][0]["goal"], "tache 1")
        self.assertEqual(status["tasks"][1]["state"], "queued")
        self.assertEqual(manager.status()["running"], False)

    def test_cancel_stops_the_task(self):
        release = threading.Event()

        def blocking(messages):
            release.wait(5)
            return ModelTurn(tool_calls=[call("open_app", app_name="Safari")])

        manager = self.make_manager([blocking])

        async def scenario():
            manager.start("tache")
            await asyncio.sleep(0.05)
            requested = manager.cancel()
            release.set()
            return requested, await manager.wait()

        requested, outcome = asyncio.run(scenario())

        self.assertTrue(requested["cancel_requested"])
        self.assertEqual(outcome.status, "cancelled")
        self.assertFalse(manager.cancel()["cancel_requested"])

    def test_invalid_goals(self):
        manager = self.make_manager([])

        async def scenario():
            return manager.start("  "), manager.start("x" * 501)

        empty, too_long = asyncio.run(scenario())

        self.assertEqual(empty["error_code"], "invalid_goal")
        self.assertEqual(too_long["error_code"], "goal_too_long")
        self.assertEqual(manager.status()["message"], "Aucune tache lancee.")

    def test_engine_creation_failure_becomes_a_failed_outcome(self):
        def broken():
            raise RuntimeError("boom")

        finished = []

        async def on_finished(goal, outcome):
            finished.append(outcome)

        manager = TaskManager(broken, on_finished=on_finished)

        async def scenario():
            manager.start("tache")
            return await manager.wait()

        outcome = asyncio.run(scenario())

        self.assertEqual(outcome.status, "failed")
        self.assertIn("boom", outcome.summary)
        self.assertEqual(len(finished), 1)


class AnnouncementTest(unittest.TestCase):
    def test_confirmation_announcement_carries_details_and_token(self):
        outcome = TaskOutcome(
            "needs_confirmation",
            "x",
            pending={
                "token": "tok1",
                "tool": "prepare_send_message",
                "target_app": "WhatsApp",
                "arguments": {"app_name": "WhatsApp", "recipient": "Paul", "text": "J'arrive"},
            },
        )

        text = announcement_for("previens Paul", outcome)

        for expected in (
            "PREPARE",
            "WhatsApp",
            "Paul",
            "J'arrive",
            'confirm_action(token="tok1")',
            'cancel_action(token="tok1")',
        ):
            self.assertIn(expected, text)

    def test_other_statuses(self):
        self.assertIn("terminee", announcement_for("g", TaskOutcome("completed", "Dossier cree.")))
        self.assertIn("annulee", announcement_for("g", TaskOutcome("cancelled", "")))
        failed = announcement_for("g", TaskOutcome("budget_exceeded", "Arret apres 25 etapes."))
        self.assertIn("n'a pas abouti", failed)
        self.assertIn("25 etapes", failed)


class AgentAnnouncementTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tempdir.cleanup()

    def make_assistant(self, base):
        factory = lambda: create_live_registry(
            memory_capability=MemoryCapability(MemoryStore(Path(self.tempdir.name) / "m.db")),
        )
        return agent.create_assistant_class(base, registry_factory=factory)()

    def test_registry_notifier_speaks_through_the_session(self):
        class WithSession(FakeAgentBase):
            session = FakeSession()

        assistant = self.make_assistant(WithSession)

        asyncio.run(assistant.registry.task_notifier("Annonce"))

        self.assertEqual(WithSession.session.replies, [{"instructions": "Annonce"}])
        self.assertIn("run_task", [t.info.name for t in assistant.kwargs["tools"]])

    def test_announcement_without_session_is_dropped_safely(self):
        class NoSession(FakeAgentBase):
            @property
            def session(self):
                raise RuntimeError("no session")

        assistant = self.make_assistant(NoSession)

        asyncio.run(assistant.announce("Annonce"))  # must not raise


class LastCompletedTest(unittest.TestCase):
    def manager(self):
        return TaskManager(lambda: PlannerEngine(ScriptedModel([]), []))

    def test_returns_goal_and_ok_tool_names(self):
        mgr = self.manager()
        mgr._goal = "préparer réunion"
        mgr._outcome = TaskOutcome(
            "completed",
            "ok",
            steps=[
                StepRecord("open_app", True),
                StepRecord("get_volume", False),  # failed step dropped
                StepRecord("browse_open_url", True),
            ],
        )

        self.assertEqual(
            mgr.last_completed(), ("préparer réunion", ["open_app", "browse_open_url"])
        )

    def test_none_when_last_task_failed(self):
        mgr = self.manager()
        mgr._goal = "x"
        mgr._outcome = TaskOutcome("failed", "ko", steps=[StepRecord("open_app", True)])
        self.assertIsNone(mgr.last_completed())

    def test_none_when_no_ok_steps(self):
        mgr = self.manager()
        mgr._goal = "x"
        mgr._outcome = TaskOutcome("completed", "ok", steps=[StepRecord("open_app", False)])
        self.assertIsNone(mgr.last_completed())


if __name__ == "__main__":
    unittest.main()
