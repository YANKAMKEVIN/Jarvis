"""Messaging capability: ensuring and navigating to the right recipient, with retries."""

import unittest

from jarvis.capabilities.messaging import MessagingCapability
from jarvis.capabilities.results import ToolResult
from messaging_fakes import (
    FakeApps,
    FakeKeyboard,
    FakeUI,
    FakeWindows,
    SequencedWindows,
    header,
    make,
)


class EnsureRecipientRetryTest(unittest.TestCase):
    def test_transient_not_frontmost_then_succeeds(self):
        # 1st verify: WhatsApp not active (Finder) -> navigable mismatch.
        # 1st navigate: focus_window not confirmed -> fails (no_window).
        # 2nd navigate: focus confirmed; re-verify sees WhatsApp + right header.
        windows = SequencedWindows(
            active_apps=["Finder", "WhatsApp"],
            focus_confirms=[False, True],
        )
        ui = FakeUI(elements=[header("Marie Curie")])
        capability = MessagingCapability(
            windows=windows,
            ui_accessibility=ui,
            apps=FakeApps(),
            keyboard=FakeKeyboard(),
            sleeper=lambda _seconds: None,
        )

        result = capability.ensure_recipient("WhatsApp", "Marie")

        self.assertTrue(result.ok)
        self.assertTrue(result.data["recipient_verified"])
        self.assertEqual(len(windows.calls), 2)  # retried focus_window once

    def test_gives_up_after_attempts_and_fails_safe(self):
        windows = SequencedWindows(
            active_apps=["Finder", "Finder", "Finder", "Finder"],
            focus_confirms=[False, False, False],
        )
        ui = FakeUI(elements=[header("Marie Curie")])
        capability = MessagingCapability(
            windows=windows,
            ui_accessibility=ui,
            apps=FakeApps(),
            keyboard=FakeKeyboard(),
            navigate_attempts=3,
            sleeper=lambda _seconds: None,
        )

        result = capability.ensure_recipient("WhatsApp", "Marie")

        self.assertFalse(result.ok)  # never confirmed -> safe refusal
        self.assertEqual(len(windows.calls), 3)  # tried the configured attempts


class EnsureRecipientTest(unittest.TestCase):
    def test_already_open_match_does_not_navigate(self):
        ui = FakeUI(elements=[header("Joel Chinda")])
        apps = FakeApps()
        keyboard = FakeKeyboard()
        capability = make(ui=ui, apps=apps, keyboard=keyboard)

        result = capability.ensure_recipient("WhatsApp", "Joel")

        self.assertTrue(result.ok)
        self.assertEqual(apps.calls, [])  # no navigation
        self.assertEqual(keyboard.calls, [])

    def test_navigates_then_verifies(self):
        # First inspection = wrong chat, second (after navigation) = right chat.
        ui = FakeUI(
            inspects=[
                ToolResult.success(
                    action="inspect_ui",
                    message="ok",
                    elements=[header("Alice Martin")],
                    truncated=False,
                ),
                ToolResult.success(
                    action="inspect_ui",
                    message="ok",
                    elements=[header("Joel Chinda")],
                    truncated=False,
                ),
            ]
        )
        apps = FakeApps()
        keyboard = FakeKeyboard()
        capability = make(ui=ui, apps=apps, keyboard=keyboard)

        result = capability.ensure_recipient("WhatsApp", "Joel")

        self.assertTrue(result.ok)
        self.assertEqual(apps.calls, [("open_app", "WhatsApp")])
        self.assertIn(("activate_ui_element", "TokenizedSearchBar_TextView"), ui.calls)
        self.assertEqual(keyboard.calls, [("type_text", "Joel"), ("press_key", "enter")])

    def test_navigation_that_still_mismatches_refuses(self):
        ui = FakeUI(
            inspects=[
                ToolResult.success(
                    action="inspect_ui",
                    message="ok",
                    elements=[header("Alice Martin")],
                    truncated=False,
                ),
                ToolResult.success(
                    action="inspect_ui",
                    message="ok",
                    elements=[header("Bob Dupont")],
                    truncated=False,
                ),
            ]
        )
        keyboard = FakeKeyboard()
        capability = make(ui=ui, keyboard=keyboard)

        result = capability.ensure_recipient("WhatsApp", "Joel")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "recipient_not_verified")
        self.assertEqual(keyboard.calls, [("type_text", "Joel"), ("press_key", "enter")])

    def test_unsupported_app_does_not_navigate(self):
        ui = FakeUI(elements=[header("Alice")])
        apps = FakeApps()
        keyboard = FakeKeyboard()
        capability = make(ui=ui, apps=apps, keyboard=keyboard)

        result = capability.ensure_recipient("Signal", "Joel")

        self.assertFalse(result.ok)
        self.assertEqual(apps.calls, [])  # no search support -> no navigation
        self.assertEqual(keyboard.calls, [])


class NavigateToRecipientTest(unittest.TestCase):
    def test_happy_path_sequence(self):
        apps = FakeApps()
        windows = FakeWindows()
        ui = FakeUI()
        keyboard = FakeKeyboard()
        capability = make(windows=windows, ui=ui, apps=apps, keyboard=keyboard)

        result = capability.navigate_to_recipient("WhatsApp", "Joel")

        self.assertTrue(result.ok)
        self.assertEqual(apps.calls, [("open_app", "WhatsApp")])
        self.assertEqual(windows.calls, [("focus_window", "WhatsApp")])
        # Focus search, clear residual text, re-focus, then type + Enter.
        self.assertEqual(
            ui.calls,
            [
                ("activate_ui_element", "TokenizedSearchBar_TextView"),
                ("set_value", "TokenizedSearchBar_TextView", ""),
                ("activate_ui_element", "TokenizedSearchBar_TextView"),
            ],
        )
        self.assertEqual(keyboard.calls, [("type_text", "Joel"), ("press_key", "enter")])

    def test_unsupported_app(self):
        result = make().navigate_to_recipient("Signal", "Joel")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "search_not_supported")

    def test_focus_window_failure_stops(self):
        windows = FakeWindows(focus_confirmed=False)
        keyboard = FakeKeyboard()
        capability = make(windows=windows, keyboard=keyboard)

        result = capability.navigate_to_recipient("WhatsApp", "Joel")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "no_window")
        self.assertEqual(keyboard.calls, [])  # never typed

    def test_search_field_not_activatable_stops(self):
        ui = FakeUI(activate_fail_queries={"TokenizedSearchBar_TextView"})
        keyboard = FakeKeyboard()
        capability = make(ui=ui, keyboard=keyboard)

        result = capability.navigate_to_recipient("WhatsApp", "Joel")

        self.assertFalse(result.ok)  # search field could not be activated
        self.assertEqual(keyboard.calls, [])  # never typed


if __name__ == "__main__":
    unittest.main()
