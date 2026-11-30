"""Shared fakes for the accessibility tools tests: AX backends and node builder."""

import unittest

from jarvis.tools.accessibility import (
    AccessibilityError,
    ApplicationServicesAccessibilityBackend,
)


class FakeAccessibilityBackend:
    def __init__(self, tree=None, trusted=True, errors=None):
        self.tree = tree or node(
            "AXWindow",
            title="Main",
            children=[
                node("AXButton", title="Continuer", actions=["AXPress"]),
            ],
        )
        self.trusted = trusted
        self.errors = errors or {}
        self.focused_calls = 0
        self.children_calls = []
        self.snapshots = []
        self.focus_calls = []
        self.press_calls = []
        self.released = []
        self.retained = []

    def focused_window(self):
        if not self.trusted:
            raise AccessibilityError(
                "Accessibility permission missing",
                "accessibility_permission_error",
            )

        self.focused_calls += 1
        return self.tree

    def element_snapshot(self, element, path):
        if tuple(path) in self.errors:
            raise self.errors[tuple(path)]

        self.snapshots.append((element.get("title"), list(path)))
        result = {key: value for key, value in element.items() if key != "children"}
        result["path"] = list(path)
        return result

    def children(self, element):
        self.children_calls.append(element.get("title"))
        return list(element.get("children", []))

    def set_focused(self, element):
        self.focus_calls.append(element.get("title"))
        element["focused"] = element.get("focus_confirms", True)

    def perform_press(self, element):
        self.press_calls.append(element.get("title"))

        if element.get("press_error"):
            raise element["press_error"]

        if element.get("role") == "AXCheckBox":
            element["selected"] = not element.get("selected", False)

    def retain(self, element):
        self.retained.append(element.get("title"))
        return element

    def release(self, element):
        if element is not None:
            self.released.append(element.get("title"))


class FakeFrontmostBackend(ApplicationServicesAccessibilityBackend):
    def __init__(
        self,
        candidates=None,
        windows_by_pid=None,
        trusted=True,
        system_error=None,
    ):
        self.candidates = candidates or []
        self.windows_by_pid = windows_by_pid or {}
        self.trusted = trusted
        self.system_error = system_error or AccessibilityError(
            "system cannot complete",
            "cannot_complete",
        )
        self.created_apps = []
        self.released = []
        self.visible_calls = 0
        self.system_calls = 0

    def ensure_trusted(self):
        if not self.trusted:
            raise AccessibilityError(
                "Accessibility permission missing",
                "accessibility_permission_error",
            )

    def _focused_window_from_system_wide(self):
        self.system_calls += 1
        raise self.system_error

    def visible_window_candidates(self):
        self.visible_calls += 1
        return [
            candidate
            for candidate in self.candidates
            if self.is_plausible_window_candidate(candidate)
        ]

    def create_application(self, pid):
        app = f"app:{pid}"
        self.created_apps.append(app)
        return app

    def copy_attribute(self, element, attribute):
        if attribute != "AXFocusedWindow":
            raise AssertionError(f"unexpected attribute {attribute}")

        pid = int(element.split(":", 1)[1])
        result = self.windows_by_pid.get(pid)

        if isinstance(result, AccessibilityError):
            raise result

        if result is None:
            raise AccessibilityError(
                "No focused window",
                "no_value",
            )

        return result

    def release(self, element):
        self.released.append(element)


def node(role, **kwargs):
    data = {
        "role": role,
        "enabled": True,
        "focused": False,
        "selected": False,
        "actions": [],
        "secure": role == "AXSecureTextField",
    }
    data.update(kwargs)
    return data


class AccessibilityToolsTestBase(unittest.TestCase):
    pass
