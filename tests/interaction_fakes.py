"""Shared fakes for the interaction capability tests (apps, windows, UI, keyboard, clipboard)."""

import unittest

from jarvis.capabilities.interaction import InteractionCapability
from jarvis.capabilities.results import ToolResult


def success(action, **data):
    return ToolResult.success(action=action, message=f"{action} ok", **data)


def failure(action, error_code="boom"):
    return ToolResult.failure(
        action=action,
        message=f"{action} failed",
        error_code=error_code,
    )


class RecordingApps:
    def __init__(self, result=None):
        self.result = result
        self.calls = []

    def open_app(self, app_name):
        self.calls.append(("open_app", app_name))
        return self.result or success("open_app", target=app_name)


class RecordingWindows:
    def __init__(
        self,
        focus_result=None,
        focus_results=None,
        active_result=None,
    ):
        self.focus_result = focus_result
        self.focus_results = list(focus_results or [])
        self.active_result = active_result
        self.calls = []

    def focus_window(self, app_name):
        self.calls.append(("focus_window", app_name))

        if self.focus_results:
            return self.focus_results.pop(0)

        return self.focus_result or success(
            "focus_window",
            command_executed=True,
            state_confirmed=True,
            target_app=app_name,
            window_title="Example",
        )

    def get_active_window(self):
        self.calls.append(("get_active_window",))
        return self.active_result or success(
            "get_active_window",
            target_app="Safari",
            window_title="Example",
        )


class RecordingUI:
    def __init__(self, focus_results=None, inspect_result=None):
        self.focus_results = list(focus_results or [])
        self.inspect_result = inspect_result
        self.calls = []

    def focus_ui_element(self, query, role=None):
        self.calls.append(("focus_ui_element", query, role))

        if self.focus_results:
            return self.focus_results.pop(0)

        return success(
            "focus_ui_element",
            command_executed=True,
            state_confirmed=True,
            query_length=len(query),
            role=role,
        )

    def inspect_ui(self, max_depth=4, max_elements=80):
        self.calls.append(("inspect_ui", max_depth, max_elements))
        return self.inspect_result or success(
            "inspect_ui",
            elements=[],
            count=0,
            truncated=False,
        )


class RecordingKeyboard:
    def __init__(
        self,
        hotkey_results=None,
        type_result=None,
        enter_result=None,
        delete_result=None,
    ):
        self.hotkey_results = list(hotkey_results or [])
        self.type_result = type_result
        self.enter_result = enter_result
        self.delete_result = delete_result
        self.calls = []

    def delete_selection(self):
        self.calls.append(("delete_selection",))
        return self.delete_result or success(
            "delete_selection",
            command_executed=True,
            state_confirmed=False,
            key="backspace",
            target_app="Safari",
            target_window="Example",
        )

    def hotkey(self, keys):
        self.calls.append(("hotkey", list(keys)))

        if self.hotkey_results:
            return self.hotkey_results.pop(0)

        return success(
            "hotkey",
            command_executed=True,
            state_confirmed=False,
            keys=list(keys),
            target_app="Safari",
            target_window="Example",
        )

    def type_text(self, text):
        self.calls.append(("type_text", text))
        return self.type_result or success(
            "type_text",
            command_executed=True,
            state_confirmed=False,
            length=len(text),
            target_app="Safari",
            target_window="Example",
        )

    def press_key(self, key):
        self.calls.append(("press_key", key))
        return self.enter_result or success(
            "press_key",
            command_executed=True,
            state_confirmed=False,
            key=key,
            target_app="Safari",
            target_window="Example",
        )


class RecordingClipboard:
    def __init__(self, results=None, repeat_last=True):
        self.results = list(results or [])
        self.repeat_last = repeat_last
        self._last = None
        self.calls = []

    def get_clipboard_text(self):
        self.calls.append(("get_clipboard_text",))

        if self.results:
            self._last = self.results.pop(0)
            return self._last

        if self.repeat_last and self._last is not None:
            return self._last

        return success(
            "get_clipboard_text",
            has_text=True,
            text="clipboard text",
            length=len("clipboard text"),
            returned_length=len("clipboard text"),
            truncated=False,
            content_type="text",
        )


class InteractionCapabilityTestBase(unittest.TestCase):
    def make_capability(
        self,
        apps=None,
        windows=None,
        ui=None,
        keyboard=None,
        clipboard=None,
        readiness_attempts=3,
        readiness_delay_seconds=0,
        clipboard_read_attempts=4,
        clipboard_read_delay_seconds=0,
        sleeper=None,
    ):
        return InteractionCapability(
            apps=apps or RecordingApps(),
            windows=windows or RecordingWindows(),
            ui_accessibility=ui or RecordingUI(),
            keyboard=keyboard or RecordingKeyboard(),
            clipboard=clipboard or RecordingClipboard(),
            readiness_attempts=readiness_attempts,
            readiness_delay_seconds=readiness_delay_seconds,
            clipboard_read_attempts=clipboard_read_attempts,
            clipboard_read_delay_seconds=clipboard_read_delay_seconds,
            sleeper=sleeper or (lambda seconds: None),
        )

    def _editable_inspect(self, truncated=False, **changes):
        base = dict(role="AXTextArea", focused=True, enabled=True, editable=True)
        return success(
            "inspect_ui",
            elements=[{**base, **changes}],
            truncated=truncated,
        )
