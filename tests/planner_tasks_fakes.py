"""Shared fakes for the planner task tests: recording capabilities, registry, session."""

from pathlib import Path

from jarvis.capabilities.memory import MemoryCapability
from jarvis.capabilities.results import ToolResult
from jarvis.live.registry import create_live_registry
from jarvis.memory.store import MemoryStore
from jarvis.planner import ToolCall


def call(name, **arguments):
    return ToolCall(id=f"c_{name}", name=name, arguments=arguments)


class RecordingInteraction:
    def __init__(self):
        self.calls = []

    def focus_app_ui_and_type(self, *args):
        self.calls.append(args)
        return ToolResult.success(action="focus_app_ui_and_type", message="ok")


class RecordingMessaging:
    def composer_query(self, app_name):
        return None

    def supports_composer_send(self, app_name):
        return False

    def ensure_recipient(self, app_name, recipient):
        return ToolResult.success(action="verify_recipient", message="ok")


class RecordingApps:
    def __init__(self):
        self.calls = []

    def is_app_running(self, app_name):
        self.calls.append(app_name)
        return ToolResult.success(action="is_app_running", message="ok", running=True)


def make_registry(model, tempdir, **kwargs):
    memory = MemoryCapability(MemoryStore(Path(tempdir) / "memory.db"))
    registry = create_live_registry(
        planner_model=model,
        memory_capability=memory,
        interaction_capability=kwargs.get("interaction", RecordingInteraction()),
        messaging_capability=RecordingMessaging(),
        app_capability=kwargs.get("apps", RecordingApps()),
    )
    tools = {tool.info.name: tool for tool in registry.livekit_tools()}
    return registry, tools, memory


class FakeSession:
    def __init__(self):
        self.replies = []

    def generate_reply(self, **kwargs):
        self.replies.append(kwargs)


class FakeAgentBase:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
