"""Interaction: editable-target checks before typing and select-all + delete."""

import unittest

from tests.test_accessibility_tools import FakeAccessibilityBackend, node
from tests.test_ui_accessibility_capability import RecordingSecurity

from interaction_fakes import (
    InteractionCapabilityTestBase,
    RecordingClipboard,
    RecordingKeyboard,
    RecordingUI,
    RecordingWindows,
    failure,
    success,
)
from jarvis.capabilities.ui_accessibility import UIAccessibilityCapability
from jarvis.tools.accessibility import AccessibilityTools


class InteractionCapabilityTest(InteractionCapabilityTestBase):
    def test_real_metadata_matching_and_recovery_before_typing(self):
        for fields in (
            {"description": "champ de recherche intelligente"},
            {"identifier": "WEB_BROWSER_ADDRESS_AND_SEARCH_FIELD"},
            {"identifier": "OTHER_SEARCH_INPUT"},
        ):
            for count in (0, 1, 2):
                with self.subTest(fields=fields, count=count):
                    backend = FakeAccessibilityBackend(
                        tree=node(
                            "AXWindow",
                            children=[node("AXTextField", **fields) for _ in range(count)],
                        )
                    )
                    ui = UIAccessibilityCapability(
                        security=RecordingSecurity(),
                        accessibility_tools=AccessibilityTools(backend=backend),
                    )
                    keyboard = RecordingKeyboard()
                    result = self.make_capability(ui=ui, keyboard=keyboard).focus_app_ui_and_type(
                        "Safari",
                        "OpenAI",
                        query="recherche",
                        press_enter=True,
                    )
                    self.assertEqual(result.ok, count == 1)
                    self.assertEqual(
                        keyboard.calls,
                        [
                            ("type_text", "OpenAI"),
                            ("press_key", "enter"),
                        ]
                        if count == 1
                        else [],
                    )
                    if count == 1:
                        self.assertFalse(result.data["state_confirmed"])
                        names = [step["name"] for step in result.data["steps"]]
                        self.assertEqual(
                            names[:3], ["open_app", "focus_window", "get_active_window"]
                        )
                        self.assertEqual(names[-2:], ["type_text", "press_key_enter"])
                        self.assertTrue(backend.focus_calls)
                    else:
                        self.assertEqual(
                            result.error_code,
                            "ambiguous_ui_element" if count == 2 else "ui_element_not_found",
                        )

    def test_query_none_requires_observed_editable_focus(self):
        base = dict(role="AXTextArea", focused=True, enabled=True, editable=True)
        for changes, accepted in (
            ({}, True),
            ({"focused": False}, False),
            ({"editable": False}, False),
            ({"editable": None}, False),
            ({"enabled": False}, False),
            ({"role": "AXButton"}, False),
            ({"secure": True}, False),
            ({"subrole": "AXSecureTextField"}, False),
        ):
            with self.subTest(changes=changes):
                ui = RecordingUI(
                    inspect_result=success(
                        "inspect_ui",
                        elements=[
                            {**base, **changes, "title": "PRIVATE_LABEL", "value": "PRIVATE_VALUE"},
                        ],
                        truncated=False,
                    )
                )
                keyboard = RecordingKeyboard()
                windows = RecordingWindows(
                    active_result=success("get_active_window", target_app="TextEdit")
                )
                result = self.make_capability(
                    ui=ui, windows=windows, keyboard=keyboard
                ).focus_app_ui_and_type(
                    "TextEdit",
                    "Bonjour",
                    press_enter=True,
                )
                self.assertEqual(result.ok, accepted)
                self.assertNotIn("PRIVATE", str(result.to_livekit_dict()))
                self.assertEqual(
                    keyboard.calls,
                    [
                        ("type_text", "Bonjour"),
                        ("press_key", "enter"),
                    ]
                    if accepted
                    else [],
                )
                if not accepted:
                    self.assertEqual(result.error_code, "editable_target_not_verified")
                    self.assertTrue(result.data["command_executed"])
                    self.assertFalse(result.data["text_command_executed"])

    def test_query_none_rejects_incomplete_missing_or_ambiguous_observation(self):
        field = dict(role="AXTextField", focused=True, enabled=True, editable=True)
        for observation in (
            success("inspect_ui", elements=[]),
            success("inspect_ui", elements=[field, field]),
            success("inspect_ui", elements=[field], truncated=True),
            success(
                "inspect_ui", elements=[field], diagnostics=[{"error_code": "cannot_complete"}]
            ),
            failure("inspect_ui", "accessibility_permission_error"),
        ):
            keyboard = RecordingKeyboard()
            result = self.make_capability(
                ui=RecordingUI(inspect_result=observation),
                keyboard=keyboard,
            ).focus_app_ui_and_type("Safari", "OpenAI", press_enter=True)
            self.assertEqual(result.error_code, "editable_target_not_verified")
            self.assertEqual(keyboard.calls, [])

    def test_enter_requires_explicitly_executed_typing(self):
        for typed in (
            failure("type_text"),
            success("type_text", command_executed=False),
            success("type_text"),
        ):
            keyboard = RecordingKeyboard(type_result=typed)
            result = self.make_capability(keyboard=keyboard).focus_app_ui_and_type(
                "Safari",
                "OpenAI",
                query="recherche",
                press_enter=True,
            )
            self.assertFalse(result.ok)
            self.assertEqual(keyboard.calls, [("type_text", "OpenAI")])


class InteractionSelectAllDeleteTest(InteractionCapabilityTestBase):
    def test_select_all_and_delete_happy_path(self):
        ui = RecordingUI(inspect_result=self._editable_inspect())
        keyboard = RecordingKeyboard()
        clipboard = RecordingClipboard()
        capability = self.make_capability(
            ui=ui,
            keyboard=keyboard,
            clipboard=clipboard,
        )

        result = capability.select_all_and_delete()

        self.assertTrue(result.ok)
        self.assertTrue(result.data["command_executed"])
        self.assertFalse(result.data["state_confirmed"])
        self.assertTrue(result.data["deletion_executed"])
        self.assertEqual(
            keyboard.calls,
            [("hotkey", ["command", "a"]), ("delete_selection",)],
        )
        self.assertEqual(clipboard.calls, [])  # no clipboard access in delete
        self.assertEqual(
            [step["name"] for step in result.data["steps"]],
            ["inspect_editable_target", "hotkey_command_a", "delete_selection"],
        )

    def test_select_all_and_delete_accepts_focused_editable_without_enabled_attribute(self):
        # TextEdit's AXTextArea exposes no AXEnabled, so `enabled` is absent
        # (not True). A focused, settable, non-secure field must still verify.
        ui = RecordingUI(
            inspect_result=success(
                "inspect_ui",
                elements=[
                    {
                        "role": "AXTextArea",
                        "focused": True,
                        "editable": True,
                        "identifier": "First Text View",
                    },
                ],
                truncated=False,
            )
        )
        keyboard = RecordingKeyboard()
        capability = self.make_capability(ui=ui, keyboard=keyboard)

        result = capability.select_all_and_delete()

        self.assertTrue(result.ok)
        self.assertTrue(result.data["deletion_executed"])
        self.assertEqual(
            keyboard.calls,
            [("hotkey", ["command", "a"]), ("delete_selection",)],
        )

    def test_select_all_and_delete_stops_when_command_a_fails(self):
        ui = RecordingUI(inspect_result=self._editable_inspect())
        keyboard = RecordingKeyboard(
            hotkey_results=[failure("hotkey", "select_failed")],
        )
        capability = self.make_capability(ui=ui, keyboard=keyboard)

        result = capability.select_all_and_delete()

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "select_failed")
        self.assertEqual(keyboard.calls, [("hotkey", ["command", "a"])])

    def test_select_all_and_delete_stops_when_command_a_not_executed(self):
        ui = RecordingUI(inspect_result=self._editable_inspect())
        keyboard = RecordingKeyboard(
            hotkey_results=[success("hotkey", command_executed=False)],
        )
        capability = self.make_capability(ui=ui, keyboard=keyboard)

        result = capability.select_all_and_delete()

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "command_not_executed")
        self.assertEqual(keyboard.calls, [("hotkey", ["command", "a"])])

    def test_select_all_and_delete_requires_verified_editable_target(self):
        two_fields = success(
            "inspect_ui",
            elements=[
                dict(role="AXTextField", focused=True, enabled=True, editable=True),
                dict(role="AXTextField", focused=True, enabled=True, editable=True),
            ],
            truncated=False,
        )
        for observation in (
            success("inspect_ui", elements=[]),
            two_fields,
            self._editable_inspect(focused=False),
            self._editable_inspect(editable=False),
            self._editable_inspect(editable=None),
            self._editable_inspect(enabled=False),
            self._editable_inspect(role="AXButton"),
            self._editable_inspect(secure=True),
            self._editable_inspect(subrole="AXSecureTextField"),
            self._editable_inspect(truncated=True),
            failure("inspect_ui", "accessibility_permission_error"),
        ):
            with self.subTest(observation=observation.data):
                ui = RecordingUI(inspect_result=observation)
                keyboard = RecordingKeyboard()
                result = self.make_capability(
                    ui=ui,
                    keyboard=keyboard,
                ).select_all_and_delete()
                self.assertEqual(result.error_code, "editable_target_not_verified")
                self.assertEqual(keyboard.calls, [])  # no Command+A, no delete

    def test_select_all_and_delete_deletes_only_once(self):
        ui = RecordingUI(inspect_result=self._editable_inspect())
        keyboard = RecordingKeyboard()
        capability = self.make_capability(ui=ui, keyboard=keyboard)

        capability.select_all_and_delete()

        self.assertEqual(keyboard.calls.count(("delete_selection",)), 1)

    def test_select_all_and_delete_uses_no_escape_or_enter(self):
        ui = RecordingUI(inspect_result=self._editable_inspect())
        keyboard = RecordingKeyboard()
        capability = self.make_capability(ui=ui, keyboard=keyboard)

        capability.select_all_and_delete()

        self.assertNotIn(("press_key", "escape"), keyboard.calls)
        self.assertNotIn(("press_key", "enter"), keyboard.calls)

    def test_select_all_and_delete_does_not_expose_field_value(self):
        ui = RecordingUI(
            inspect_result=success(
                "inspect_ui",
                elements=[
                    dict(
                        role="AXTextArea",
                        focused=True,
                        enabled=True,
                        editable=True,
                        title="PRIVATE_LABEL",
                        value="PRIVATE_VALUE",
                    ),
                ],
                truncated=False,
            )
        )
        capability = self.make_capability(ui=ui)

        result = capability.select_all_and_delete()

        self.assertTrue(result.ok)
        self.assertNotIn("PRIVATE", str(result.to_livekit_dict()))


if __name__ == "__main__":
    unittest.main()
