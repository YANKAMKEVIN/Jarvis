"""Roomless Gemini Live session, controlled from the desktop worker thread."""

from __future__ import annotations

import asyncio
import os
import time
import traceback
import uuid
from collections import deque
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event
from time import monotonic
from types import SimpleNamespace

from jarvis.activity import log_event
from jarvis.desktop.devices import AudioDeviceError
from jarvis.desktop.live_runtime_controls import (  # noqa: F401 -- re-exported
    MAX_TYPED_CHARS,
    LiveRuntimeControlsMixin,
)
from jarvis.desktop.live_runtime_events import LiveRuntimeEventsMixin
from jarvis.desktop.live_runtime_session import LiveRuntimeSession
from jarvis.desktop.live_setup import (  # noqa: F401 -- re-exported
    DEFAULT_TURN_SILENCE_MS,
    UNAVAILABLE_MODELS,
    VoiceSetupError,
    choose_live_model,
    create_components,
    desktop_turn_detection_config,
    introduced_marker_path,
    long_session_options,
    preload_live_plugins,
    prepare_environment,
    session_greeting,
    setup_failure,
    setup_step,
    turn_silence_ms,
)
from jarvis.desktop.presentation import project_activity, project_task
from jarvis.live.confirmation import note_user_turn_from_text

ANNOUNCEMENT_MAX_AGE = 120.0
ANNOUNCEMENT_GAP = 5.0  # lets the agent state leave "listening" before the next one


class LiveRuntime(
    LiveRuntimeSession,
    LiveRuntimeControlsMixin,
    LiveRuntimeEventsMixin,
):
    def __init__(
        self, emit, factory=create_components, prepare=prepare_environment, wake_factory=None
    ):
        self.emit = emit
        self.wake_factory = wake_factory
        self.wake_mode_requested = Event()
        self.wake_listener = None
        self.factory = factory
        self.voice_override = None
        from jarvis.desktop.experience_core import TurnProgress, UndoLedger

        self.turn_progress = TurnProgress()
        self.undo_ledger = UndoLedger()
        self.desktop_requests = Queue(maxsize=10)
        self.desktop_task = None
        self.profile = {}
        self.profile_dirty = True
        self.service_calls = {}
        self.result_recorder = None
        self.prepare = prepare
        self.stop_requested = Event()
        self.mute_requested = Event()
        self.ptt_release_requested = Event()
        self.ptt_mode_requested = Event()
        self.interrupt_requested = Event()
        self.ready = False
        self.failed = False
        self.agent_state = "listening"
        self.user_state = "listening"
        self.components = None
        self.interruption_task = None
        self.seen_items = deque(maxlen=512)
        self.sounds_requested = Event()
        self.cancel_task_requested = Event()
        self.task_cancellations = Queue(maxsize=32)
        self.observed_tools = set()
        self.activity_serial = 0
        # Mission results have no other spoken channel: they never expire.
        self.task_announcements = deque()
        self.last_task_snapshot = None
        self.last_pending_snapshot = None
        self.input_choice = self.output_choice = None
        self.closing = False
        self.announcements = Queue(maxsize=32)
        self.routine_requests = Queue(maxsize=10)
        self.typed_messages = Queue(maxsize=5)

    def _admit(self, queue, value):
        if self.stop_requested.is_set() or self.closing:
            return False
        try:
            queue.put_nowait(value)
        except Full:
            return False
        return True

    async def _queue_missed_reminders(self):
        """Reminders delivered since the last session, said once Jarvis is idle."""
        from jarvis.schedule.missed import (
            missed_announcement,
            missed_reminders,
            read_last_session_end,
        )

        store = getattr(self.components.assistant.registry, "reminder_store", None)
        if store is None:
            return None
        try:
            rows = await asyncio.to_thread(missed_reminders, store, read_last_session_end())
        except Exception:
            return None  # Never block the session on the reminder store.
        instructions = missed_announcement(rows)
        if instructions is not None:
            await self._announce_task(instructions)
        return instructions

    async def _announce_task(self, instructions):
        while len(self.task_announcements) >= 10:
            if self.stop_requested.is_set() or self.closing:
                return False
            await asyncio.sleep(0.02)
        if self.stop_requested.is_set() or self.closing:
            return False
        self.task_announcements.append((monotonic(), instructions))
        return True

    def announce(self, message):
        """Queue a proactive alert; spoken only once Jarvis is idle, never over a reply."""
        return self._admit(self.announcements, (monotonic(), message))

    def _registry_activity(self, event):
        self.activity_serial += 1
        self.turn_progress.response()
        if event.get("phase") == "started":
            label = project_activity(event["tool"], None, event["id"], "started")["label"]
            self.service_calls[event["id"]] = [label, monotonic(), False]
        else:
            self.service_calls.pop(event["id"], None)
        if event.get("phase") == "result":
            before = tuple(self.undo_ledger.tickets)
            self.undo_ledger.record(event.get("tool"), event.get("result"))
            if tuple(self.undo_ledger.tickets) != before:
                self.emit({"type": "undo_available", "tickets": self.undo_ledger.summaries()})
        self.observed_tools.add(event["tool"])
        from jarvis.desktop.experience_core import ACTION_LABELS

        projected = project_activity(
            event["tool"], event.get("result"), event["id"], event["phase"]
        )
        projected["label"] = ACTION_LABELS.get(event["tool"], projected["label"])
        self.emit(projected)
        if event.get("phase") == "result" and self.profile.get("history"):
            from jarvis.desktop.result_history import ResultRecorder, archive_receipt

            if self.result_recorder is None:
                self.result_recorder = ResultRecorder(
                    on_error=lambda: self.emit(
                        {
                            "type": "desktop_result",
                            "ok": False,
                            "message": "Stockage indisponible : certains résultats n’ont pas pu être archivés. Les cartes de la session restent disponibles.",
                        }
                    )
                )
            row = archive_receipt(event["tool"], event["id"], event.get("result"), projected)
            if row and not self.result_recorder.submit(row):
                self.emit(
                    {
                        "type": "desktop_result",
                        "ok": False,
                        "message": "Historique occupé : ce résultat n’a pas été archivé. Les cartes restent disponibles dans la session.",
                    }
                )

    async def _start(self):
        c = self.components
        task = asyncio.create_task(c.session.start(agent=c.assistant, record=False))
        try:
            while not task.done() and not self.stop_requested.is_set():
                await asyncio.wait({task}, timeout=0.05)
            if self.stop_requested.is_set():
                return False
            await task
            return True
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
