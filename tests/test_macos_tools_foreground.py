"""open_app only says "opened" when the app really came to the front."""

import unittest
from unittest.mock import patch

from jarvis.tools.macos import MacOSTools
from macos_tools_fakes import FakeCompletedProcess

SAFARI = "com.apple.Safari"
TERMINAL = "com.apple.Terminal"


class FakeMac:
    """A scripted macOS: which app is in front, and whether `activate` is obeyed."""

    def __init__(self, front, known=SAFARI, activation_works=True, front_readable=True):
        self.front = front
        self.known = known
        self.activation_works = activation_works
        self.front_readable = front_readable
        self.commands = []

    def run(self, command, **_kwargs):
        self.commands.append(command)
        if command[:2] == ["open", "-a"]:
            return FakeCompletedProcess()
        if command[0] == "osascript" and command[2].startswith("id of application"):
            if self.known is None:
                return FakeCompletedProcess(returncode=1, stderr="introuvable")
            return FakeCompletedProcess(stdout=f"{self.known}\n")
        if command[0] == "osascript" and command[2].endswith("to activate"):
            if self.activation_works:
                self.front = self.known
            return FakeCompletedProcess()
        if command == ["lsappinfo", "front"]:
            return FakeCompletedProcess(stdout="ASN:0x0-0x1b01b:\n" if self.front_readable else "")
        if command[:4] == ["lsappinfo", "info", "-only", "bundleid"]:
            return FakeCompletedProcess(stdout=f'"CFBundleIdentifier"="{self.front}"\n')
        raise AssertionError(f"unexpected command: {command}")

    def activations(self):
        return [
            command
            for command in self.commands
            if command[0] == "osascript" and "activate" in command[2]
        ]


class OpenAppForegroundTest(unittest.TestCase):
    def open_safari(self, mac):
        with (
            patch("jarvis.tools.macos.subprocess.run", side_effect=mac.run),
            patch("jarvis.tools.macos_foreground.time.sleep") as sleep,
        ):
            message = MacOSTools().open_app("Safari")
        return message, sleep

    def test_says_opened_when_the_app_comes_to_the_front_by_itself(self):
        mac = FakeMac(front=SAFARI)

        message, sleep = self.open_safari(mac)

        self.assertEqual(message, "Safari a ete ouvert.")
        self.assertEqual(mac.activations(), [])
        sleep.assert_not_called()

    def test_brings_forward_an_app_that_started_behind_the_current_window(self):
        mac = FakeMac(front=TERMINAL)

        message, _sleep = self.open_safari(mac)

        self.assertEqual(message, "Safari a ete ouvert.")
        self.assertEqual(
            mac.activations(), [["osascript", "-e", 'tell application "Safari" to activate']]
        )
        self.assertEqual(mac.front, SAFARI)

    def test_tells_the_truth_when_macos_keeps_the_app_in_the_background(self):
        mac = FakeMac(front=TERMINAL, activation_works=False)

        message, sleep = self.open_safari(mac)

        self.assertEqual(
            message,
            "Safari est lance mais reste en arriere-plan : macOS ne l'a pas laisse passer au premier plan.",
        )
        self.assertEqual(len(mac.activations()), 1)
        self.assertTrue(sleep.called)

    def test_compares_bundle_identifiers_without_minding_their_case(self):
        mac = FakeMac(front="com.apple.safari")

        message, _sleep = self.open_safari(mac)

        self.assertEqual(message, "Safari a ete ouvert.")

    def test_keeps_the_plain_answer_when_the_app_cannot_be_identified(self):
        mac = FakeMac(front=TERMINAL, known=None)

        message, _sleep = self.open_safari(mac)

        self.assertEqual(message, "Safari a ete ouvert.")
        self.assertNotIn(["lsappinfo", "front"], mac.commands)

    def test_keeps_the_plain_answer_when_macos_will_not_say_which_app_is_in_front(self):
        mac = FakeMac(front=TERMINAL, front_readable=False)

        message, _sleep = self.open_safari(mac)

        self.assertEqual(message, "Safari a ete ouvert.")
        self.assertEqual(mac.activations(), [])

    def test_escapes_the_name_in_every_script(self):
        mac = FakeMac(front=TERMINAL, known="com.example.app")

        with (
            patch("jarvis.tools.macos.subprocess.run", side_effect=mac.run),
            patch("jarvis.tools.macos_foreground.time.sleep"),
        ):
            MacOSTools().open_app('Mon "App"')

        scripts = [command[2] for command in mac.commands if command[0] == "osascript"]
        self.assertEqual(
            scripts,
            ['id of application "Mon \\"App\\""', 'tell application "Mon \\"App\\"" to activate'],
        )

    def test_a_missing_system_command_does_not_break_opening(self):
        def run(command, **_kwargs):
            if command[:2] == ["open", "-a"]:
                return FakeCompletedProcess()
            raise FileNotFoundError(command[0])

        with patch("jarvis.tools.macos.subprocess.run", side_effect=run):
            message = MacOSTools().open_app("Safari")

        self.assertEqual(message, "Safari a ete ouvert.")


if __name__ == "__main__":
    unittest.main()
