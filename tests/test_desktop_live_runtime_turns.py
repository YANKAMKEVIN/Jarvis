"""Desktop live runtime: alerts, push-to-talk, routines, announcements, shutdown and confirmation turns."""

import asyncio
from types import SimpleNamespace as NS

from desktop_live_runtime_fakes import (
    TurnRegistry,
    components,
    until,
)
from jarvis.desktop.live_runtime import LiveRuntime


def test_proactive_alerts_wait_for_idle_and_drop_stale_ones(monkeypatch):
    import jarvis.desktop.live_runtime as live_runtime

    monkeypatch.setattr(live_runtime, "ANNOUNCEMENT_GAP", 0.0)

    async def scenario():
        c = components()
        replies = []
        greeting = c.session.generate_reply
        c.session.generate_reply = lambda **kw: (replies.append(kw["instructions"]), greeting(**kw))
        runtime = LiveRuntime(lambda e: None, factory=lambda: c, prepare=lambda: None)
        task = asyncio.create_task(runtime.run())
        await until(lambda: runtime.ready)
        assert len(replies) == 1  # greeting only
        c.session.handlers["agent_state_changed"](NS(new_state="speaking"))
        runtime.announce("Le processeur tourne à 95 %.")
        await asyncio.sleep(0.15)
        assert len(replies) == 1  # never over a reply in progress
        c.session.handlers["agent_state_changed"](NS(new_state="listening"))
        await until(lambda: len(replies) == 2)
        assert "Le processeur tourne à 95 %." in replies[1] and "pas une demande" in replies[1]
        runtime.announcements.put((live_runtime.monotonic() - 3600, "vieille alerte"))
        await until(runtime.announcements.empty)  # consumed, then dropped as stale
        assert len(replies) == 2
        runtime.stop()
        await asyncio.wait_for(task, 1)
        assert not any("vieille alerte" in r for r in replies)

    asyncio.run(scenario())


def test_hold_mode_skips_greeting_and_release_before_ready_never_opens_capture():
    async def scenario():
        c = components()
        calls = []
        c.session.generate_reply = lambda **kw: calls.append(kw)
        runtime = LiveRuntime(lambda e: None, factory=lambda: c, prepare=lambda: None)
        runtime.set_push_to_talk(True)
        runtime.set_muted(True)
        runtime.finish_push_to_talk()
        task = asyncio.create_task(runtime.run())
        await until(lambda: runtime.ready)
        assert not c.audio.mic_open and not calls
        runtime.set_muted(False)
        await until(lambda: c.audio.mic_open)
        runtime.finish_push_to_talk()
        await until(lambda: not c.audio.mic_open)
        runtime.stop()
        await asyncio.wait_for(task, 1)

    asyncio.run(scenario())


def test_routine_request_uses_stored_goal_and_same_task_manager():
    from unittest.mock import Mock

    async def scenario():
        c = components()
        c.assistant.registry.macro_store = NS(get=Mock(return_value={"goal": "Read my agenda"}))
        c.assistant.registry.tasks = NS(
            start=Mock(return_value={"ok": True, "task_id": "routine-task"})
        )

        class MacroTool:
            info = NS(name="run_macro")

            async def __call__(self, name):
                row = c.assistant.registry.macro_store.get(name)
                return c.assistant.registry.tasks.start(row["goal"])

        c.assistant.jarvis_tools = [MacroTool()]
        events = []
        runtime = LiveRuntime(events.append, factory=lambda: c, prepare=lambda: None)
        runtime.run_routine("Ma journée")
        task = asyncio.create_task(runtime.run())
        await until(lambda: c.assistant.registry.tasks.start.called)
        c.assistant.registry.macro_store.get.assert_called_once_with("Ma journée")
        c.assistant.registry.tasks.start.assert_called_once_with("Read my agenda")
        assert any(e.get("type") == "activity" and e.get("status") == "received" for e in events)
        runtime.stop()
        await asyncio.wait_for(task, 1)

    asyncio.run(scenario())


def test_muted_microphone_does_not_hide_real_thinking_or_speaking_states():
    runtime = LiveRuntime(lambda e: None)
    runtime.set_muted(True)
    for state in ("thinking", "speaking"):
        runtime.agent_state = state
        assert runtime.presentation_state() == state
    runtime.agent_state = "listening"
    assert runtime.presentation_state() == "muted"


def test_routine_ui_invokes_existing_guarded_tool_and_cannot_bypass_safe_mode(tmp_path):
    from unittest.mock import Mock

    from jarvis.live.registry import create_live_registry
    from jarvis.macros import MacroStore

    async def scenario():
        store = MacroStore(tmp_path / "routines.db")
        store.save("Focus", "Read agenda")
        registry = create_live_registry(
            macro_store=store, memory_capability=NS(log_action=lambda *a, **k: None)
        )
        tools = registry.livekit_tools()
        registry.tasks.start = Mock(return_value={"ok": True, "task_id": "same-manager"})
        c = components()
        c.assistant.registry = registry
        c.assistant.jarvis_tools = tools
        events = []
        runtime = LiveRuntime(events.append)
        runtime.components = c
        await runtime._launch_routine("Focus")
        registry.tasks.start.assert_called_once_with("Read agenda")
        registry.read_only_mode = True
        await runtime._launch_routine("Focus")
        assert registry.tasks.start.call_count == 1
        assert any(e.get("type") == "activity" and e.get("status") == "error" for e in events)
        assert events[-1]["type"] == "routine_result" and events[-1]["reason"] == "read_only_mode"
        await registry.aclose()

    asyncio.run(scenario())


def test_task_announcement_waits_until_push_to_talk_is_released():
    async def scenario():
        c = components()
        calls = []
        c.session.generate_reply = lambda **kw: calls.append(kw)
        runtime = LiveRuntime(lambda e: None, factory=lambda: c, prepare=lambda: None)
        runtime.set_push_to_talk(True)
        task = asyncio.create_task(runtime.run())
        await until(lambda: runtime.ready)
        await runtime._announce_task("Mission completed")
        await asyncio.sleep(0.08)
        assert not calls
        runtime.finish_push_to_talk()
        await until(lambda: bool(calls))
        assert calls[0]["instructions"] == "Mission completed"
        runtime.stop()
        await asyncio.wait_for(task, 1)

    asyncio.run(scenario())


def test_presentation_requests_cross_runtime_bridge_and_detach_on_close():
    async def scenario():
        events = []
        c = components()
        registry = c.assistant.registry
        registry.presentation = None
        registry.set_presentation_observer = lambda observer: setattr(
            registry, "presentation", observer
        )
        runtime = LiveRuntime(events.append, factory=lambda: c, prepare=lambda: None)
        task = asyncio.create_task(runtime.run())
        await until(lambda: runtime.ready)
        registry.presentation({"type": "avatar_dance", "action": "start"})
        assert events[-1] == {"type": "avatar_dance", "action": "start"}
        assert c.audio.mic_open  # Presentation does not interrupt the voice session.
        runtime.stop()
        await asyncio.wait_for(task, 1)
        assert registry.presentation is None

    asyncio.run(scenario())


def test_announcements_wait_for_the_user_to_finish_and_task_results_never_expire(monkeypatch):
    import jarvis.desktop.live_runtime as live_runtime

    monkeypatch.setattr(live_runtime, "ANNOUNCEMENT_GAP", 0.0)

    async def scenario():
        c = components()
        calls = []
        c.session.generate_reply = lambda **kw: calls.append(kw["instructions"])
        runtime = LiveRuntime(lambda e: None, factory=lambda: c, prepare=lambda: None)
        task = asyncio.create_task(runtime.run())
        await until(lambda: runtime.ready)
        calls.clear()  # greeting
        c.session.handlers["user_state_changed"](NS(new_state="speaking"))
        runtime.announce("Disque presque plein.")
        await asyncio.sleep(0.15)
        assert calls == []  # never over the user's sentence
        c.session.handlers["user_state_changed"](NS(new_state="listening"))
        await until(lambda: len(calls) == 1)
        assert "Disque presque plein." in calls[0]
        # A mission result queued long ago is still spoken.
        runtime.task_announcements.append(
            (live_runtime.monotonic() - 3600, "Message prêt pour Marie.")
        )
        await until(lambda: len(calls) == 2)
        assert calls[1] == "Message prêt pour Marie."
        runtime.stop()
        await asyncio.wait_for(task, 1)

    asyncio.run(scenario())


def test_shutdown_closes_microphone_before_waiting_for_desktop_cleanup():
    async def scenario():
        c = components()
        runtime = LiveRuntime(lambda _: None, factory=lambda: c, prepare=lambda: None)
        cleanup_started, release = asyncio.Event(), asyncio.Event()

        async def slow_action():
            try:
                await asyncio.Event().wait()
            finally:
                cleanup_started.set()
                await release.wait()

        session = asyncio.create_task(runtime.run())
        try:
            await until(lambda: runtime.ready)
            runtime.desktop_task = asyncio.create_task(slow_action())
            await asyncio.sleep(0.01)
            runtime.stop()
            await asyncio.wait_for(cleanup_started.wait(), 0.5)
            assert c.audio.closed
            assert not c.audio.mic_open
            assert runtime.closing
        finally:
            release.set()
            runtime.stop()
            await asyncio.wait_for(session, 1)

    asyncio.run(scenario())


def test_continuous_cancellation_producer_cannot_starve_mute():
    async def scenario():
        c = components()
        runtime = LiveRuntime(lambda _: None, factory=lambda: c, prepare=lambda: None)
        processed = []

        def cancel(*_):
            processed.append(1)
            if len(processed) < 100:
                runtime.cancel_task("again")

        c.assistant.registry.tasks = NS(cancel=cancel, all=lambda: [])
        task = asyncio.create_task(runtime.run())
        try:
            await until(lambda: runtime.ready)
            runtime.cancel_task("first")
            runtime.set_muted(True)
            await until(lambda: not c.audio.mic_open)
            assert len(processed) == 32
        finally:
            runtime.stop()
            await asyncio.wait_for(task, 1)

    asyncio.run(scenario())


def test_jarvis_introduces_itself_once_then_only_welcomes_back(tmp_path, monkeypatch):
    from jarvis.desktop.live_runtime import session_greeting
    from jarvis.live.prompts import LIVE_SESSION_GREETING, LIVE_SESSION_WELCOME_BACK

    monkeypatch.setenv("JARVIS_INTRODUCED_PATH", str(tmp_path / "state" / "introduced"))
    assert session_greeting() == LIVE_SESSION_GREETING
    assert session_greeting() == LIVE_SESSION_WELCOME_BACK
    assert session_greeting() == LIVE_SESSION_WELCOME_BACK
    assert "ne te présente pas" in LIVE_SESSION_WELCOME_BACK


def test_unwritable_marker_falls_back_to_introduction(tmp_path, monkeypatch):
    from jarvis.desktop.live_runtime import session_greeting
    from jarvis.live.prompts import LIVE_SESSION_GREETING

    blocker = tmp_path / "file"
    blocker.write_text("")
    monkeypatch.setenv("JARVIS_INTRODUCED_PATH", str(blocker / "introduced"))
    assert session_greeting() == LIVE_SESSION_GREETING


def test_user_speech_unlocks_confirmation_but_agent_turns_do_not():
    from jarvis.live.confirmation import ConfirmationNeedsUserTurn

    async def scenario():
        c = components()
        c.assistant.registry = registry = TurnRegistry()
        runtime = LiveRuntime(lambda event: None, factory=lambda: c, prepare=lambda: None)
        task = asyncio.create_task(runtime.run())
        await until(lambda: runtime.ready)
        store = registry.pending_actions
        token = store.register("send_message", lambda: "sent")

        # Agent-side events and empty transcripts are not a user answer.
        c.session.handlers["conversation_item_added"](
            NS(item=NS(id="a1", role="assistant", text_content="Je l'envoie ?", interrupted=False))
        )
        c.session.handlers["user_input_transcribed"](NS(transcript="  ", is_final=False))
        try:
            store.confirm(token)
        except ConfirmationNeedsUserTurn:
            pass
        else:
            raise AssertionError("confirmed without the user speaking")

        # A partial transcript arrives before the model answers: it counts.
        c.session.handlers["user_input_transcribed"](NS(transcript="ou", is_final=False))
        assert store.confirm(token).executor() == "sent"

        # A user conversation item (e.g. typed text) counts as well.
        second = store.register("send_message", lambda: "again")
        c.session.handlers["conversation_item_added"](
            NS(item=NS(id="u2", role="user", text_content="oui", interrupted=False))
        )
        assert store.confirm(second).executor() == "again"

        runtime.stop()
        await asyncio.wait_for(task, 1)

    asyncio.run(scenario())
