"""Interaction: search-field recovery, open-and-type variants and step privacy."""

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


class InteractionFocusRecoveryTest(InteractionCapabilityTestBase):
    def test_focus_app_ui_and_type_recovery_finds_unique_search_field(self):
        ui = RecordingUI(
            focus_results=[
                failure("focus_ui_element", "ui_element_not_found"),
                success(
                    "focus_ui_element",
                    command_executed=True,
                    state_confirmed=True,
                ),
            ],
            inspect_result=success(
                "inspect_ui",
                elements=[
                    {"role": "AXButton", "title": "Partager"},
                    {
                        "role": "AXTextField",
                        "title": "champ de recherche intelligente",
                    },
                ],
                count=2,
                truncated=False,
            ),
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
            role="AXTextField",
        )

        self.assertTrue(result.ok)
        self.assertEqual(
            ui.calls,
            [
                ("focus_ui_element", "barre de recherche", "AXTextField"),
                ("inspect_ui", 6, 150),
                (
                    "focus_ui_element",
                    "champ de recherche intelligente",
                    "AXTextField",
                ),
            ],
        )
        self.assertEqual(keyboard.calls, [("type_text", "OpenAI")])
        self.assertIn("focus_ui_element_recovery", [step["name"] for step in result.data["steps"]])

    def test_focus_app_ui_and_type_recovery_finds_unique_ax_search_field(self):
        ui = RecordingUI(
            focus_results=[
                failure("focus_ui_element", "ui_element_not_found"),
                success(
                    "focus_ui_element",
                    command_executed=True,
                    state_confirmed=True,
                ),
            ],
            inspect_result=success(
                "inspect_ui",
                elements=[
                    {"role": "AXButton", "title": "Partager"},
                    {
                        "role": "AXSearchField",
                        "description": "Search or enter website name",
                        "actions": ["AXConfirm"],
                    },
                ],
                count=2,
                truncated=False,
            ),
        )
        keyboard = RecordingKeyboard()
        capability = self.make_capability(ui=ui, keyboard=keyboard)

        result = capability.focus_app_ui_and_type(
            "Safari",
            "OpenAI",
            query="barre de recherche",
        )

        self.assertTrue(result.ok)
        self.assertEqual(
            ui.calls,
            [
                ("focus_ui_element", "barre de recherche", None),
                ("inspect_ui", 6, 150),
                ("focus_ui_element", "Search or enter website name", None),
            ],
        )
        self.assertEqual(keyboard.calls, [("type_text", "OpenAI")])

    def test_focus_app_ui_and_type_recovery_no_candidate_does_not_type(self):
        ui = RecordingUI(
            focus_results=[failure("focus_ui_element", "ui_element_not_found")],
            inspect_result=success(
                "inspect_ui",
                elements=[{"role": "AXButton", "title": "Partager"}],
            ),
        )
        keyboard = RecordingKeyboard()
        capability = self.make_capability(ui=ui, keyboard=keyboard)

        result = capability.focus_app_ui_and_type(
            "Safari",
            "OpenAI",
            query="barre de recherche",
        )

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "ui_element_not_found")
        self.assertEqual(keyboard.calls, [])

    def test_focus_app_ui_and_type_recovery_ambiguous_does_not_type(self):
        ui = RecordingUI(
            focus_results=[failure("focus_ui_element", "ui_element_not_found")],
            inspect_result=success(
                "inspect_ui",
                elements=[
                    {"role": "AXTextField", "title": "champ de recherche"},
                    {"role": "AXTextField", "title": "recherche intelligente"},
                ],
            ),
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
        self.assertEqual(result.error_code, "ambiguous_ui_element")
        self.assertEqual(keyboard.calls, [])

    def test_focus_app_ui_and_type_recovered_focus_unconfirmed_does_not_type(self):
        ui = RecordingUI(
            focus_results=[
                failure("focus_ui_element", "ui_element_not_found"),
                success(
                    "focus_ui_element",
                    command_executed=True,
                    state_confirmed=False,
                ),
            ],
            inspect_result=success(
                "inspect_ui",
                elements=[{"role": "AXTextField", "title": "champ de recherche"}],
            ),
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
        self.assertEqual(keyboard.calls, [])

    def test_focus_app_ui_and_type_does_not_recover_other_ui_errors(self):
        ui = RecordingUI(
            focus_results=[failure("focus_ui_element", "accessibility_permission_error")],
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
        self.assertEqual(result.error_code, "accessibility_permission_error")
        self.assertEqual(ui.calls, [("focus_ui_element", "barre de recherche", None)])
        self.assertEqual(keyboard.calls, [])

    def test_focus_app_ui_and_type_short_query_b_does_not_recover_barre(self):
        ui = RecordingUI(
            focus_results=[failure("focus_ui_element", "ui_element_not_found")],
            inspect_result=success(
                "inspect_ui",
                elements=[{"role": "AXCheckBox", "description": "barré"}],
            ),
        )
        keyboard = RecordingKeyboard()
        windows = RecordingWindows(
            active_result=success(
                "get_active_window",
                target_app="TextEdit",
                window_title="Untitled",
            ),
        )
        capability = self.make_capability(
            windows=windows,
            ui=ui,
            keyboard=keyboard,
        )

        result = capability.focus_app_ui_and_type("TextEdit", "x", query="B")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "ui_element_not_found")
        self.assertEqual(keyboard.calls, [])

    def test_open_app_and_focus_ui_does_not_type(self):
        ui = RecordingUI()
        keyboard = RecordingKeyboard()
        capability = self.make_capability(ui=ui, keyboard=keyboard)

        result = capability.open_app_and_focus_ui(
            "Safari",
            "barre de recherche",
        )

        self.assertTrue(result.ok)
        self.assertTrue(result.data["state_confirmed"])
        self.assertEqual(ui.calls, [("focus_ui_element", "barre de recherche", None)])
        self.assertEqual(keyboard.calls, [])

    def test_open_app_and_type_types_directly_without_ax_field_check(self):
        ui = RecordingUI()
        keyboard = RecordingKeyboard()
        capability = self.make_capability(ui=ui, keyboard=keyboard)

        result = capability.open_app_and_type("Safari", "Bonjour")

        self.assertTrue(result.ok)
        self.assertFalse(result.data["state_confirmed"])
        self.assertEqual(
            keyboard.calls,
            [("type_text", "Bonjour"), ("press_key", "enter")],
        )
        self.assertEqual(ui.calls, [])  # no AX inspection/focus at all

    def test_open_app_and_type_stops_on_active_window_mismatch(self):
        windows = RecordingWindows(
            active_result=success(
                "get_active_window",
                target_app="JARVIS",
                window_title="Chat",
            )
        )
        keyboard = RecordingKeyboard()
        capability = self.make_capability(windows=windows, keyboard=keyboard)

        result = capability.open_app_and_type("Claude", "Bonjour")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "active_window_mismatch")
        self.assertEqual(keyboard.calls, [])  # nothing typed into the wrong app

    def test_open_app_and_type_stops_when_open_fails(self):
        apps = RecordingApps(result=failure("open_app", "app_missing"))
        keyboard = RecordingKeyboard()
        capability = self.make_capability(apps=apps, keyboard=keyboard)

        result = capability.open_app_and_type("Claude", "Bonjour")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "app_missing")
        self.assertEqual(keyboard.calls, [])

    def test_interaction_steps_do_not_include_raw_text_or_query(self):
        capability = self.make_capability()

        result = capability.focus_app_ui_and_type(
            "Safari",
            "SECRET_TEXT",
            query="SECRET_QUERY",
        )

        self.assertTrue(result.ok)
        self.assertEqual(result.data["text_length"], len("SECRET_TEXT"))
        self.assertEqual(result.data["query_length"], len("SECRET_QUERY"))
        self.assertNotIn("SECRET_TEXT", str(result.to_livekit_dict()))
        self.assertNotIn("SECRET_QUERY", str(result.to_livekit_dict()))


if __name__ == "__main__":
    unittest.main()
