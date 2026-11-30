"""Messaging capability: recipient verification, composer lookup and sending."""

import unittest

from jarvis.capabilities.messaging import MessagingCapability
from jarvis.capabilities.results import ToolResult
from messaging_fakes import (
    FakeKeyboard,
    FakeUI,
    FakeWindows,
    header,
    make,
    message_bubble,
)


class VerifyRecipientTest(unittest.TestCase):
    def test_verified_when_header_names_recipient(self):
        result = make().verify_recipient("WhatsApp", "Joel")

        self.assertTrue(result.ok)
        self.assertTrue(result.data["recipient_verified"])
        self.assertEqual(result.data["target_app"], "WhatsApp")

    def test_header_mismatch_refuses(self):
        ui = FakeUI(elements=[header("Alice Martin")])

        result = make(ui=ui).verify_recipient("WhatsApp", "Joel")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "recipient_not_verified")
        self.assertEqual(result.data["reason"], "header_mismatch")

    def test_missing_header_refuses(self):
        ui = FakeUI(elements=[{"role": "AXStaticText", "title": "Discussions"}])

        result = make(ui=ui).verify_recipient("WhatsApp", "Joel")

        self.assertFalse(result.ok)
        self.assertEqual(result.data["reason"], "conversation_header_not_found")

    def test_name_in_message_bubble_never_verifies(self):
        # "Joel" appears only inside a message body, not in the header.
        ui = FakeUI(
            elements=[
                header("Alice Martin"),
                message_bubble("Votre message, Envoye a Joel, Lu"),
            ]
        )

        result = make(ui=ui).verify_recipient("WhatsApp", "Joel")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "recipient_not_verified")

    def test_refuses_when_app_not_active(self):
        windows = FakeWindows(
            active=ToolResult.success(
                action="get_active_window",
                message="ok",
                target_app="Safari",
            )
        )

        result = make(windows=windows).verify_recipient("WhatsApp", "Joel")

        self.assertFalse(result.ok)
        self.assertEqual(result.data["reason"], "active_app_mismatch")

    def test_propagates_window_read_failure(self):
        windows = FakeWindows(
            active=ToolResult.failure(
                action="get_active_window",
                message="echec",
                error_code="no_window",
            )
        )

        result = make(windows=windows).verify_recipient("WhatsApp", "Joel")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "no_window")

    def test_short_recipient_is_rejected(self):
        result = make().verify_recipient("WhatsApp", "K")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "invalid_recipient")

    def test_full_name_matches_header(self):
        result = make().verify_recipient("WhatsApp", "Joel Chinda")

        self.assertTrue(result.ok)


class ComposerQueryTest(unittest.TestCase):
    def test_known_app_returns_composer_identifier(self):
        capability = make()

        self.assertEqual(capability.composer_query("WhatsApp"), "ChatBar_ComposerTextView")
        self.assertEqual(capability.composer_query("whatsapp"), "ChatBar_ComposerTextView")

    def test_unknown_app_returns_none(self):
        self.assertIsNone(make().composer_query("Claude"))
        self.assertIsNone(make().composer_query(None))

    def test_composer_queries_are_overridable(self):
        capability = MessagingCapability(
            windows=FakeWindows(),
            ui_accessibility=FakeUI(),
            composer_queries={"signal": "Signal_Composer"},
        )

        self.assertEqual(capability.composer_query("Signal"), "Signal_Composer")
        self.assertIsNone(capability.composer_query("WhatsApp"))


class SendTextTest(unittest.TestCase):
    def test_focuses_types_then_presses_send_and_confirms_emptied(self):
        ui = FakeUI(send_button_present=True, composer_value_after="")
        keyboard = FakeKeyboard()
        result = make(ui=ui, keyboard=keyboard).send_text("WhatsApp", "Salut")

        self.assertTrue(result.ok)
        self.assertTrue(result.data["state_confirmed"])  # composer emptied
        # Focus composer (present), clear, re-focus, (type), press send, verify empty.
        self.assertEqual(ui.calls[0], ("activate_ui_element", "ChatBar_ComposerTextView"))
        self.assertEqual(ui.calls[1], ("set_value", "ChatBar_ComposerTextView", ""))
        self.assertEqual(ui.calls[2], ("activate_ui_element", "ChatBar_ComposerTextView"))
        self.assertEqual(ui.calls[3], ("activate_ui_element", "ChatBar_SendButton"))
        self.assertEqual(ui.calls[4], ("read_value", "ChatBar_ComposerTextView"))
        self.assertEqual(keyboard.calls, [("type_text", "Salut")])  # real keystrokes

    def test_missing_send_button_means_text_did_not_register_and_sends_nothing(self):
        ui = FakeUI(send_button_present=False)
        keyboard = FakeKeyboard()
        result = make(ui=ui, keyboard=keyboard).send_text("WhatsApp", "Salut")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "composer_not_filled")
        self.assertNotIn("read_value", [call[0] for call in ui.calls])  # never got to verify

    def test_not_emptied_after_send_is_command_executed_but_unconfirmed(self):
        ui = FakeUI(send_button_present=True, composer_value_after="Salut")
        result = make(ui=ui).send_text("WhatsApp", "Salut")

        self.assertTrue(result.ok)
        self.assertTrue(result.data["command_executed"])
        self.assertFalse(result.data["state_confirmed"])

    def test_waits_for_composer_then_sends(self):
        # Composer missing on the first two tries (pane not rendered / narrow
        # window), then appears: send should succeed after retrying.
        ui = FakeUI(send_button_present=True, composer_value_after="", composer_misses=2)
        windows = FakeWindows()
        result = make(ui=ui, windows=windows, keyboard=FakeKeyboard()).send_text(
            "WhatsApp", "Salut"
        )

        self.assertTrue(result.ok)
        self.assertIn(("focus_window", "WhatsApp"), windows.calls)
        self.assertIn(("maximize_window", "WhatsApp"), windows.calls)  # widened to reveal pane

    def test_composer_never_appears_fails_safe(self):
        ui = FakeUI(composer_misses=99)  # never appears
        result = make(ui=ui, windows=FakeWindows(), keyboard=FakeKeyboard()).send_text(
            "WhatsApp", "Salut"
        )

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "composer_not_visible")

    def test_unsupported_app_refuses(self):
        result = make().send_text("Claude", "Salut")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "composer_unsupported")

    def test_empty_text_refused(self):
        result = make().send_text("WhatsApp", "   ")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "invalid_text")


if __name__ == "__main__":
    unittest.main()
