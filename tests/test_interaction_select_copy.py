"""Interaction: select-all + copy, clipboard observation and bounded retries."""

import unittest

from interaction_fakes import (
    InteractionCapabilityTestBase,
    RecordingClipboard,
    RecordingKeyboard,
    failure,
    success,
)


class InteractionSelectAllCopyTest(InteractionCapabilityTestBase):
    def test_select_all_and_copy_runs_hotkeys_in_order(self):
        keyboard = RecordingKeyboard()
        clipboard = RecordingClipboard(
            results=[
                success(
                    "get_clipboard_text",
                    has_text=False,
                    length=0,
                    returned_length=0,
                    truncated=False,
                    content_type="no_text_detected",
                ),
                success(
                    "get_clipboard_text",
                    has_text=True,
                    text="copied",
                    length=6,
                    returned_length=6,
                    truncated=False,
                    content_type="text",
                ),
            ]
        )
        capability = self.make_capability(keyboard=keyboard, clipboard=clipboard)

        result = capability.select_all_and_copy()

        self.assertTrue(result.ok)
        self.assertTrue(result.data["command_executed"])
        self.assertTrue(result.data["state_confirmed"])
        self.assertTrue(result.data["clipboard_verified"])
        self.assertTrue(result.data["clipboard_has_text"])
        self.assertEqual(result.data["clipboard_length"], 6)
        self.assertTrue(result.data["copy_observed"])
        self.assertTrue(result.data["new_copy_proven"])
        self.assertEqual(
            keyboard.calls,
            [
                ("hotkey", ["command", "a"]),
                ("hotkey", ["command", "c"]),
            ],
        )
        self.assertEqual(
            [step["name"] for step in result.data["steps"]],
            [
                "get_clipboard_text_before",
                "hotkey_command_a",
                "hotkey_command_c",
                "get_clipboard_text_after",
            ],
        )
        self.assertEqual(
            clipboard.calls,
            [("get_clipboard_text",), ("get_clipboard_text",)],
        )

    def test_select_all_and_copy_stops_when_select_fails(self):
        keyboard = RecordingKeyboard(
            hotkey_results=[failure("hotkey", "select_failed")],
        )
        clipboard = RecordingClipboard()
        capability = self.make_capability(keyboard=keyboard, clipboard=clipboard)

        result = capability.select_all_and_copy()

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "select_failed")
        self.assertEqual(result.data["failed_step"], "hotkey_command_a")
        self.assertEqual(keyboard.calls, [("hotkey", ["command", "a"])])
        self.assertEqual(clipboard.calls, [("get_clipboard_text",)])

    def test_select_all_and_copy_stops_when_select_is_not_executed(self):
        keyboard = RecordingKeyboard(
            hotkey_results=[
                success("hotkey", command_executed=False, state_confirmed=False),
            ],
        )
        capability = self.make_capability(keyboard=keyboard)

        result = capability.select_all_and_copy()

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "command_not_executed")
        self.assertEqual(keyboard.calls, [("hotkey", ["command", "a"])])

    def test_select_all_and_copy_allows_unconfirmed_command_a(self):
        keyboard = RecordingKeyboard(
            hotkey_results=[
                success("hotkey", command_executed=True, state_confirmed=False),
                success("hotkey", command_executed=True, state_confirmed=False),
            ],
        )
        capability = self.make_capability(keyboard=keyboard)

        result = capability.select_all_and_copy()

        self.assertTrue(result.ok)
        self.assertEqual(len(keyboard.calls), 2)

    def test_select_all_and_copy_does_not_confirm_when_copy_fails(self):
        keyboard = RecordingKeyboard(
            hotkey_results=[
                success("hotkey", command_executed=True, state_confirmed=False),
                failure("hotkey", "copy_failed"),
            ],
        )
        clipboard = RecordingClipboard()
        capability = self.make_capability(keyboard=keyboard, clipboard=clipboard)

        result = capability.select_all_and_copy()

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "copy_failed")
        self.assertEqual(result.data["failed_step"], "hotkey_command_c")
        self.assertEqual(clipboard.calls, [("get_clipboard_text",)])

    def test_select_all_and_copy_does_not_confirm_when_after_read_fails(self):
        keyboard = RecordingKeyboard()
        clipboard = RecordingClipboard(
            results=[
                success("get_clipboard_text", has_text=False),
                failure("get_clipboard_text", "clipboard_read_failed"),
            ]
        )
        capability = self.make_capability(keyboard=keyboard, clipboard=clipboard)

        result = capability.select_all_and_copy()

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "clipboard_read_failed")
        self.assertFalse(result.data["clipboard_verified"])
        self.assertFalse(result.data["clipboard_has_text"])

    def test_select_all_and_copy_reports_empty_clipboard_after_copy(self):
        clipboard = RecordingClipboard(
            results=[
                success("get_clipboard_text", has_text=False),
                success("get_clipboard_text", has_text=False, length=0),
            ]
        )
        capability = self.make_capability(clipboard=clipboard)

        result = capability.select_all_and_copy()

        self.assertTrue(result.ok)
        self.assertFalse(result.data["state_confirmed"])
        self.assertTrue(result.data["clipboard_verified"])
        self.assertFalse(result.data["clipboard_has_text"])

    def test_select_all_and_copy_does_not_confirm_identical_clipboard(self):
        clipboard = RecordingClipboard(
            results=[
                success("get_clipboard_text", has_text=True, text="same", length=4),
                success("get_clipboard_text", has_text=True, text="same", length=4),
            ]
        )
        capability = self.make_capability(clipboard=clipboard)

        result = capability.select_all_and_copy()

        self.assertTrue(result.ok)
        self.assertFalse(result.data["state_confirmed"])
        self.assertTrue(result.data["clipboard_verified"])
        self.assertTrue(result.data["clipboard_has_text"])
        self.assertFalse(result.data["clipboard_changed"])
        self.assertFalse(result.data["copy_observed"])
        self.assertFalse(result.data["new_copy_proven"])

    def test_select_all_and_copy_does_not_expose_clipboard_text(self):
        clipboard = RecordingClipboard(
            results=[
                success("get_clipboard_text", has_text=True, text="SECRET_OLD", length=10),
                success("get_clipboard_text", has_text=True, text="SECRET_NEW", length=10),
            ]
        )
        capability = self.make_capability(clipboard=clipboard)

        result = capability.select_all_and_copy()

        payload = str(result.to_livekit_dict())

        self.assertNotIn("SECRET_OLD", payload)
        self.assertNotIn("SECRET_NEW", payload)

    def test_select_all_and_copy_retries_until_clipboard_observable(self):
        clipboard = RecordingClipboard(
            results=[
                success("get_clipboard_text", has_text=False),  # before
                success("get_clipboard_text", has_text=False),  # after 1 (lagging)
                success("get_clipboard_text", has_text=False),  # after 2 (lagging)
                success(
                    "get_clipboard_text",
                    has_text=True,
                    text="copied",
                    length=6,
                ),  # after 3 (now observable)
            ]
        )
        sleeps = []
        capability = self.make_capability(
            clipboard=clipboard,
            clipboard_read_attempts=4,
            clipboard_read_delay_seconds=0.12,
            sleeper=sleeps.append,
        )

        result = capability.select_all_and_copy()

        self.assertTrue(result.ok)
        self.assertTrue(result.data["state_confirmed"])
        self.assertTrue(result.data["new_copy_proven"])
        self.assertEqual(result.data["clipboard_read_attempts"], 3)
        self.assertEqual(len(clipboard.calls), 4)  # before + 3 after reads
        self.assertEqual(sleeps, [0.12, 0.12])

    def test_select_all_and_copy_clipboard_retry_is_bounded_when_always_empty(self):
        keyboard = RecordingKeyboard()
        clipboard = RecordingClipboard(
            results=[
                success("get_clipboard_text", has_text=False),  # before
                success("get_clipboard_text", has_text=False),  # after (repeated)
            ]
        )
        sleeps = []
        capability = self.make_capability(
            keyboard=keyboard,
            clipboard=clipboard,
            clipboard_read_attempts=3,
            clipboard_read_delay_seconds=0.1,
            sleeper=sleeps.append,
        )

        result = capability.select_all_and_copy()

        self.assertTrue(result.ok)
        self.assertFalse(result.data["state_confirmed"])
        self.assertFalse(result.data["clipboard_has_text"])
        self.assertEqual(result.data["clipboard_read_attempts"], 3)
        self.assertEqual(len(clipboard.calls), 1 + 3)  # bounded, never more
        self.assertEqual(len(sleeps), 2)
        self.assertEqual(
            keyboard.calls,
            [("hotkey", ["command", "a"]), ("hotkey", ["command", "c"])],
        )  # no second Command+C

    def test_select_all_and_copy_observes_immediately_without_sleeping(self):
        clipboard = RecordingClipboard(
            results=[
                success("get_clipboard_text", has_text=False),  # before
                success(
                    "get_clipboard_text",
                    has_text=True,
                    text="copied",
                    length=6,
                ),  # after 1 (already observable)
            ]
        )
        sleeps = []
        capability = self.make_capability(clipboard=clipboard, sleeper=sleeps.append)

        result = capability.select_all_and_copy()

        self.assertTrue(result.data["state_confirmed"])
        self.assertEqual(result.data["clipboard_read_attempts"], 1)
        self.assertEqual(sleeps, [])


if __name__ == "__main__":
    unittest.main()
