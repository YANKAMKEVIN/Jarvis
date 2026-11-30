"""Interaction: open app, focus a UI element and type, with readiness checks."""

import unittest

from interaction_fakes import (
    InteractionCapabilityTestBase,
    RecordingApps,
    RecordingKeyboard,
    RecordingUI,
    RecordingWindows,
    failure,
    success,
)


class InteractionFocusAndTypeTest(InteractionCapabilityTestBase):
    def test_focus_app_ui_and_type_runs_strict_sequence(self):
        apps = RecordingApps()
        windows = RecordingWindows()
        ui = RecordingUI()
        keyboard = RecordingKeyboard()
        capability = self.make_capability(
            apps=apps,
            windows=windows,
            ui=ui,
            keyboard=keyboard,
        )

        result = capability.focus_app_ui_and_type(
            "Safari",
            "OpenAI",
            query="barre de recherche",
            role="AXTextField",
            press_enter=True,
        )

        self.assertTrue(result.ok)
        self.assertEqual(apps.calls, [("open_app", "Safari")])
        self.assertEqual(
            windows.calls,
            [("focus_window", "Safari"), ("get_active_window",)],
        )
        self.assertEqual(
            ui.calls,
            [("focus_ui_element", "barre de recherche", "AXTextField")],
        )
        self.assertEqual(
            keyboard.calls,
            [("type_text", "OpenAI"), ("press_key", "enter")],
        )
        self.assertEqual(result.data["text_length"], len("OpenAI"))
        self.assertNotIn("text", result.data)

    def test_focus_app_ui_and_type_stops_when_open_app_fails(self):
        apps = RecordingApps(result=failure("open_app", "app_missing"))
        keyboard = RecordingKeyboard()
        capability = self.make_capability(apps=apps, keyboard=keyboard)

        result = capability.focus_app_ui_and_type("Safari", "OpenAI")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "app_missing")
        self.assertEqual(result.data["failed_step"], "open_app")
        self.assertEqual(keyboard.calls, [])

    def test_focus_app_ui_and_type_never_types_when_focus_window_unconfirmed(self):
        windows = RecordingWindows(
            focus_result=success(
                "focus_window",
                command_executed=True,
                state_confirmed=False,
                target_app="Safari",
            ),
        )
        keyboard = RecordingKeyboard()
        capability = self.make_capability(windows=windows, keyboard=keyboard)

        result = capability.focus_app_ui_and_type("Safari", "OpenAI")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "state_not_confirmed")
        self.assertEqual(result.data["failed_step"], "focus_window")
        self.assertEqual(keyboard.calls, [])

    def test_focus_app_ui_and_type_never_types_when_active_window_mismatches(self):
        windows = RecordingWindows(
            active_result=success(
                "get_active_window",
                target_app="JARVIS",
                window_title="Chat",
            ),
        )
        keyboard = RecordingKeyboard()
        capability = self.make_capability(windows=windows, keyboard=keyboard)

        result = capability.focus_app_ui_and_type("Safari", "OpenAI")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "active_window_mismatch")
        self.assertEqual(result.data["failed_step"], "get_active_window")
        self.assertEqual(result.data["observed_app"], "JARVIS")
        self.assertEqual(keyboard.calls, [])

    def test_focus_app_ui_and_type_retries_temporary_no_window_after_open(self):
        apps = RecordingApps()
        windows = RecordingWindows(
            focus_results=[
                failure("focus_window", "no_window"),
                success(
                    "focus_window",
                    command_executed=True,
                    state_confirmed=True,
                    target_app="Safari",
                ),
            ],
            active_result=success(
                "get_active_window",
                target_app="Safari",
                window_title="Example",
            ),
        )
        keyboard = RecordingKeyboard()
        sleeps = []
        capability = self.make_capability(
            apps=apps,
            windows=windows,
            keyboard=keyboard,
            readiness_attempts=2,
            readiness_delay_seconds=0.1,
            sleeper=sleeps.append,
        )

        result = capability.focus_app_ui_and_type("Safari", "OpenAI", query="recherche")

        self.assertTrue(result.ok)
        self.assertEqual(apps.calls, [("open_app", "Safari")])
        self.assertEqual(
            windows.calls,
            [
                ("focus_window", "Safari"),
                ("focus_window", "Safari"),
                ("get_active_window",),
            ],
        )
        self.assertEqual(sleeps, [0.1])
        self.assertEqual(keyboard.calls, [("type_text", "OpenAI")])

    def test_focus_app_ui_and_type_readiness_timeout_does_not_type(self):
        windows = RecordingWindows(
            focus_results=[
                failure("focus_window", "no_window"),
                failure("focus_window", "no_window"),
            ],
        )
        keyboard = RecordingKeyboard()
        sleeps = []
        capability = self.make_capability(
            windows=windows,
            keyboard=keyboard,
            readiness_attempts=2,
            readiness_delay_seconds=0.1,
            sleeper=sleeps.append,
        )

        result = capability.focus_app_ui_and_type("Safari", "OpenAI")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "no_window")
        self.assertEqual(result.data["failed_step"], "focus_window")
        self.assertEqual(
            windows.calls,
            [("focus_window", "Safari"), ("focus_window", "Safari")],
        )
        self.assertEqual(sleeps, [0.1])
        self.assertEqual(keyboard.calls, [])

    def test_focus_app_ui_and_type_does_not_retry_non_readiness_error(self):
        windows = RecordingWindows(
            focus_results=[failure("focus_window", "security_denied")],
        )
        keyboard = RecordingKeyboard()
        capability = self.make_capability(windows=windows, keyboard=keyboard)

        result = capability.focus_app_ui_and_type("Safari", "OpenAI")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "security_denied")
        self.assertEqual(windows.calls, [("focus_window", "Safari")])
        self.assertEqual(keyboard.calls, [])

    def test_focus_app_ui_and_type_does_not_duplicate_mutating_actions_during_readiness(self):
        apps = RecordingApps()
        windows = RecordingWindows(
            focus_results=[
                failure("focus_window", "no_window"),
                success(
                    "focus_window",
                    command_executed=True,
                    state_confirmed=True,
                    target_app="Safari",
                ),
            ],
        )
        ui = RecordingUI()
        keyboard = RecordingKeyboard()
        capability = self.make_capability(
            apps=apps,
            windows=windows,
            ui=ui,
            keyboard=keyboard,
            readiness_attempts=2,
        )

        result = capability.focus_app_ui_and_type(
            "Safari",
            "OpenAI",
            query="barre de recherche",
            press_enter=True,
        )

        self.assertTrue(result.ok)
        self.assertEqual(apps.calls, [("open_app", "Safari")])
        self.assertEqual(ui.calls, [("focus_ui_element", "barre de recherche", None)])
        self.assertEqual(
            keyboard.calls,
            [("type_text", "OpenAI"), ("press_key", "enter")],
        )

    def test_focus_app_ui_and_type_never_types_when_ui_target_missing(self):
        ui = RecordingUI(
            focus_results=[failure("focus_ui_element", "ui_element_not_found")],
        )
        keyboard = RecordingKeyboard()
        windows = RecordingWindows(
            active_result=success(
                "get_active_window",
                target_app="Safari",
                window_title="Example",
            ),
        )
        capability = self.make_capability(
            windows=windows,
            ui=ui,
            keyboard=keyboard,
        )

        result = capability.focus_app_ui_and_type(
            "Safari",
            "OpenAI",
            query="barre de recherche",
        )

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "ui_element_not_found")
        self.assertEqual(result.data["failed_step"], "focus_ui_element")
        self.assertEqual(keyboard.calls, [])
        self.assertEqual(
            ui.calls,
            [
                ("focus_ui_element", "barre de recherche", None),
                ("inspect_ui", 6, 150),
            ],
        )

    def test_focus_app_ui_and_type_never_types_when_ui_focus_unconfirmed(self):
        ui = RecordingUI(
            focus_results=[
                success(
                    "focus_ui_element",
                    command_executed=True,
                    state_confirmed=False,
                ),
            ],
        )
        keyboard = RecordingKeyboard()
        windows = RecordingWindows(
            active_result=success(
                "get_active_window",
                target_app="Safari",
                window_title="Example",
            ),
        )
        capability = self.make_capability(
            windows=windows,
            ui=ui,
            keyboard=keyboard,
        )

        result = capability.focus_app_ui_and_type(
            "Safari",
            "OpenAI",
            query="barre de recherche",
        )

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "state_not_confirmed")
        self.assertEqual(result.data["failed_step"], "focus_ui_element")
        self.assertEqual(keyboard.calls, [])


if __name__ == "__main__":
    unittest.main()
