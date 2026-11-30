"""Shared fakes for the planner tests: tools, clock and HTTP response."""

import asyncio
import io

from livekit.agents import function_tool

from jarvis.planner import (
    ToolCall,
)


class FakeTools:
    """Real LiveKit function tools (schemas included) backed by recorders."""

    def __init__(self, open_app_ok=True):
        self.calls = []
        self.open_app_ok = open_app_ok

        @function_tool(name="open_app", description="Ouvre une app.")
        async def open_app(app_name: str) -> dict:
            self.calls.append(("open_app", app_name))
            if self.open_app_ok:
                return {"ok": True, "state_confirmed": True, "app": app_name}
            return {"ok": False, "error_code": "app_not_found", "message": "introuvable"}

        @function_tool(name="get_active_window", description="Fenetre active.")
        async def get_active_window() -> dict:
            self.calls.append(("get_active_window",))
            return {"ok": True, "target_app": "Safari", "big": "x" * 5000}

        @function_tool(name="prepare_send_message", description="Prepare un envoi.")
        async def prepare_send_message(app_name: str, text: str) -> dict:
            self.calls.append(("prepare_send_message", app_name))
            return {
                "ok": True,
                "requires_confirmation": True,
                "token": "tok123",
                "target_app": app_name,
            }

        @function_tool(name="confirm_action", description="Confirme.")
        async def confirm_action(token: str) -> dict:
            self.calls.append(("confirm_action", token))
            return {"ok": True}

        self.tools = [open_app, get_active_window, prepare_send_message, confirm_action]


def call(name, **arguments):
    return ToolCall(id=f"c_{name}", name=name, arguments=arguments)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def run(engine, goal="Ouvre Safari", cancel=None):
    return asyncio.run(engine.run(goal, cancel))


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
