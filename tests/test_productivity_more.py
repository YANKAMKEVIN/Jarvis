"""More productivity tests (split from test_productivity.py)."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

from jarvis.capabilities.checklists import ChecklistsCapability
from jarvis.capabilities.notes import NotesCapability
from jarvis.capabilities.results import ToolResult
from jarvis.live.registry import ToolRegistry
from jarvis.planner import ModelTurn, PlannerEngine, ScriptedModel
from jarvis.planner.engine import TaskOutcome
from jarvis.planner.tasks import TaskManager
from test_productivity import document, until


def test_paused_and_dependency_waiters_are_cancelled_on_shutdown():
    async def scenario():
        class Engine:
            async def run(self, goal, cancel, on_step):
                await until(cancel.is_set)
                return TaskOutcome("cancelled", "stop")

        manager = TaskManager(Engine)
        first = manager.start("first")["task_id"]
        second = manager.start("second", after_id=first)["task_id"]
        manager.pause(second)
        manager.cancel_all()
        await manager.wait()
        assert manager.status(second)["state"] == "cancelled" and not manager.desktop_gate.busy

    asyncio.run(scenario())


def test_pause_while_waiting_for_capacity_releases_the_desktop_lease_immediately():
    from livekit.agents import function_tool

    from jarvis.planner import ToolCall

    async def scenario():
        entered, release = [], asyncio.Event()

        @function_tool(name="web_answer", description="Fake research")
        async def research() -> dict:
            entered.append(True)
            await release.wait()
            return {"ok": True}

        def factory():
            return PlannerEngine(
                ScriptedModel(
                    [
                        ModelTurn(tool_calls=[ToolCall(id="c", name="web_answer", arguments={})]),
                        ModelTurn(text="done"),
                    ]
                ),
                [research],
            )

        manager = TaskManager(factory)
        manager.start("research A", read_only=True)
        manager.start("research B", read_only=True)
        await until(lambda: len(entered) == 2)
        queued = manager.start("desktop")["task_id"]
        await until(lambda: manager.desktop_gate.busy)
        assert manager.pause(queued)["ok"]
        await until(lambda: not manager.desktop_gate.busy)
        assert len(entered) == 2 and manager.status(queued)["state"] == "paused"
        manager.cancel(queued)
        release.set()
        await manager.wait()

    asyncio.run(scenario())


def test_real_voice_adapters_use_capabilities_without_native_registry_construction(tmp_path):
    async def scenario():
        registry = ToolRegistry.__new__(ToolRegistry)

        async def log(*args):
            pass

        registry._log_action = log
        registry.notes = NotesCapability(tmp_path / "notes")
        registry.checklists = ChecklistsCapability(tmp_path / "checklists.db")
        registry.calendar = SimpleNamespace(
            read_interval=lambda *a: ToolResult.success("read", "ok", events=[])
        )
        registry.document = document([])
        registry.task_notifier = None
        tools = {t.info.name: t for t in registry.livekit_tools()}
        note_id = Path(registry.notes.save_note("Une idée", "Projet").data["path"]).name
        assert (await tools["search_notes"]("idée"))["notes"][0]["note_id"] == note_id
        assert (await tools["read_note"](note_id))["ok"]
        assert (await tools["append_note"](note_id, "Suite"))["ok"]
        assert (await tools["manage_checklist"]("create", text="Bagages"))["list_id"]
        assert (await tools["find_free_slots"]("2026-10-19T09:00Z", "2026-10-19T18:00Z"))["slots"]
        assert (await tools["calendar_conflicts"]("2026-10-19T09:00Z", "2026-10-19T18:00Z"))[
            "conflicts"
        ] == []
        assert (await tools["compare_documents"]("left", "right"))["ok"]
        assert (await tools["extract_document_actions"]("left"))["ok"]
        timer_id = (await tools["start_timer"](100, "Essai"))["id"]
        assert (await tools["list_timers"]())["timers"]
        assert (await tools["cancel_timer"](timer_id))["state"] == "cancelled"
        assert not (await tools["pause_task"]("missing"))["ok"]
        assert not (await tools["resume_task"]("missing"))["ok"]
        await registry.timers.aclose()

    asyncio.run(scenario())
