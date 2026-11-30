"""Shared fakes for the memory tests: broken store, temporary memory mixin, recording capabilities."""

import tempfile
from pathlib import Path

from jarvis.capabilities.memory import MemoryCapability
from jarvis.capabilities.results import ToolResult
from jarvis.memory.store import MemoryStore


class BrokenStore:
    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise OSError("disk unavailable")

        return fail


class TempMemoryMixin:
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tempdir.name) / "memory.db")
        self.memory = MemoryCapability(self.store)

    def tearDown(self):
        self.tempdir.cleanup()


class RecordingInteraction:
    def __init__(self):
        self.calls = []

    def focus_app_ui_and_type(self, *args):
        self.calls.append(args)
        return ToolResult.success(action="focus_app_ui_and_type", message="ok")


class RecordingMessaging:
    def __init__(self):
        self.calls = []

    def composer_query(self, app_name):
        return None

    def supports_composer_send(self, app_name):
        return False

    def ensure_recipient(self, app_name, recipient):
        self.calls.append((app_name, recipient))
        return ToolResult.success(action="verify_recipient", message="ok")
