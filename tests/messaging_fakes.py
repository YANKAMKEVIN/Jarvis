"""Shared fakes for the messaging capability tests: Messages window, UI tree, apps and keyboard."""

from jarvis.capabilities.messaging import MessagingCapability
from jarvis.capabilities.results import ToolResult


# Mirrors WhatsApp's real structure: the open conversation's recipient is the
# description of the NavigationBar_HeaderViewButton; message bubbles carry their
# own text (and names) in description but must never be used to verify.
def header(description="Joel Chinda"):
    return {
        "role": "AXButton",
        "identifier": "NavigationBar_HeaderViewButton",
        "description": description,
    }


def message_bubble(description):
    return {
        "role": "AXStaticText",
        "identifier": "WAMessageBubbleTableViewCell",
        "description": description,
    }


class FakeWindows:
    def __init__(self, active=None, focus_confirmed=True):
        self.active = active or ToolResult.success(
            action="get_active_window",
            message="ok",
            target_app="WhatsApp",
        )
        self.focus_confirmed = focus_confirmed
        self.calls = []

    def get_active_window(self):
        return self.active

    def focus_window(self, app_name):
        self.calls.append(("focus_window", app_name))
        return ToolResult.success(
            action="focus_window",
            message="ok",
            state_confirmed=self.focus_confirmed,
            target_app=app_name,
        )

    def maximize_window(self, app_name=None):
        self.calls.append(("maximize_window", app_name))
        return ToolResult.success(
            action="maximize_window",
            message="ok",
            state_confirmed=True,
        )


class FakeUI:
    def __init__(
        self,
        elements=None,
        inspect=None,
        inspects=None,
        focus_confirmed=True,
        send_button_present=True,
        composer_value_after="",
        activate_fail_queries=(),
        composer_misses=0,
    ):
        if inspects is not None:
            self._inspects = list(inspects)
        elif inspect is not None:
            self._inspects = [inspect]
        else:
            self._inspects = [
                ToolResult.success(
                    action="inspect_ui",
                    message="ok",
                    elements=elements if elements is not None else [header()],
                    truncated=False,
                )
            ]
        self.focus_confirmed = focus_confirmed
        self.send_button_present = send_button_present
        self.composer_value_after = composer_value_after
        self.activate_fail_queries = set(activate_fail_queries)
        self._composer_misses = composer_misses
        self.calls = []

    def set_value(self, query, value, role=None):
        self.calls.append(("set_value", query, value))
        return ToolResult.success(
            action="set_value",
            message="ok",
            command_executed=True,
            state_confirmed=True,
        )

    def activate_ui_element(self, query, role=None):
        self.calls.append(("activate_ui_element", query))
        if query == "ChatBar_ComposerTextView" and self._composer_misses > 0:
            self._composer_misses -= 1
            return ToolResult(
                ok=False,
                action="activate_ui_element",
                message="ko",
                data={},
                error_code="ui_element_not_found",
            )
        send_fail = query == "ChatBar_SendButton" and not self.send_button_present
        if send_fail or query in self.activate_fail_queries:
            return ToolResult(
                ok=False,
                action="activate_ui_element",
                message="ko",
                data={},
                error_code="ui_element_not_found",
            )
        return ToolResult.success(
            action="activate_ui_element",
            message="ok",
            command_executed=True,
            state_confirmed=False,
        )

    def read_value(self, query, role=None):
        self.calls.append(("read_value", query))
        return ToolResult.success(
            action="read_value",
            message="ok",
            value=self.composer_value_after,
        )

    def inspect_ui(self, max_depth=4, max_elements=80):
        self.calls.append(("inspect_ui", max_depth, max_elements))
        if len(self._inspects) > 1:
            return self._inspects.pop(0)
        return self._inspects[0]

    def focus_ui_element(self, query, role=None):
        self.calls.append(("focus_ui_element", query, role))
        return ToolResult.success(
            action="focus_ui_element",
            message="ok",
            state_confirmed=self.focus_confirmed,
            query_length=len(query),
            role=role,
        )


class FakeApps:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = []

    def open_app(self, app_name):
        self.calls.append(("open_app", app_name))
        if self.ok:
            return ToolResult.success(action="open_app", message="ok", target=app_name)
        return ToolResult.failure(action="open_app", message="ko", error_code="app_missing")


class FakeKeyboard:
    def __init__(self):
        self.calls = []

    def type_text(self, text):
        self.calls.append(("type_text", text))
        return ToolResult.success(
            action="type_text",
            message="ok",
            command_executed=True,
            state_confirmed=False,
        )

    def press_key(self, key):
        self.calls.append(("press_key", key))
        return ToolResult.success(
            action="press_key",
            message="ok",
            command_executed=True,
            state_confirmed=False,
        )


def make(windows=None, ui=None, apps=None, keyboard=None):
    return MessagingCapability(
        windows=windows or FakeWindows(),
        ui_accessibility=ui or FakeUI(),
        apps=apps or FakeApps(),
        keyboard=keyboard or FakeKeyboard(),
        sleeper=lambda _seconds: None,
    )


class SequencedWindows:
    """Windows whose active app and focus confirmation follow fixed sequences,
    to simulate an app that is not frontmost at first then settles."""

    def __init__(self, active_apps, focus_confirms):
        self._active_apps = list(active_apps)
        self._focus_confirms = list(focus_confirms)
        self.calls = []

    def get_active_window(self):
        app = self._active_apps.pop(0) if self._active_apps else "WhatsApp"
        return ToolResult.success(
            action="get_active_window",
            message="ok",
            target_app=app,
        )

    def focus_window(self, app_name):
        self.calls.append(("focus_window", app_name))
        confirmed = self._focus_confirms.pop(0) if self._focus_confirms else True
        return ToolResult.success(
            action="focus_window",
            message="ok",
            state_confirmed=confirmed,
            target_app=app_name,
        )
