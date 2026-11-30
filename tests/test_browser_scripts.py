"""Characterization of the AppleScript sent to the browsers.

The script builders moved from tools/browser.py to tools/browser_scripts.py
without any change: this fingerprint was taken on the code before the move.
If a script is changed on purpose, update the fingerprint in the same commit.
"""

import hashlib
import unittest

from jarvis.tools.browser import TAB_RECORD_SEPARATOR as BROWSER_SEPARATOR
from jarvis.tools.browser import BrowserTools
from jarvis.tools.browser_scripts import TAB_RECORD_SEPARATOR, BrowserScriptsMixin

FINGERPRINT = "69d1cf9202f9764f8b408fb3eae17be0fc4985386287cde5247e4f6602d54df3"


def all_scripts() -> list[str]:
    tools = BrowserTools(runner=lambda script: (0, "", ""))
    parts = []
    for browser in ("Safari", "Google Chrome"):
        for url in ('https://example.com/a?b="c"', "x\\y"):
            for new_tab in (True, False):
                parts.append(tools._open_script(browser, url, new_tab))
        parts += [
            tools._active_tab_script(browser),
            tools._list_tabs_script(browser),
            tools._activate_tab_script(browser, 3),
        ]
    return parts


class BrowserScriptsTest(unittest.TestCase):
    def test_scripts_are_byte_identical_to_the_pre_split_version(self):
        digest = hashlib.sha256("\n--\n".join(all_scripts()).encode()).hexdigest()
        self.assertEqual(digest, FINGERPRINT)

    def test_quotes_and_backslashes_are_escaped(self):
        script = BrowserTools(runner=lambda s: (0, "", ""))._open_script(
            "Safari", 'https://e.com/?q="x"\\', True
        )
        self.assertIn('\\"x\\"\\\\', script)

    def test_browser_tools_uses_the_shared_builders_and_separator(self):
        self.assertTrue(issubclass(BrowserTools, BrowserScriptsMixin))
        self.assertIs(BROWSER_SEPARATOR, TAB_RECORD_SEPARATOR)
        for name in (
            "_open_script",
            "_active_tab_script",
            "_list_tabs_script",
            "_activate_tab_script",
            "_escape",
        ):
            self.assertNotIn(name, vars(BrowserTools))


if __name__ == "__main__":
    unittest.main()
