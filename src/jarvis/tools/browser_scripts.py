"""AppleScript sources sent to Safari and Chrome by BrowserTools (pure strings)."""

from __future__ import annotations

from jarvis.tools.applescript import escape_applescript

TAB_RECORD_SEPARATOR = "__JARVIS_TAB__"

# Per-browser AppleScript property names. Safari and Chrome expose the same
# concepts under different nouns (name vs title, current tab vs active tab).
_DIALECT = {
    "Safari": {
        "tab_title": "name",
        "active_tab": "current tab of front window",
        "active_index": "index of current tab of front window",
    },
    "Google Chrome": {
        "tab_title": "title",
        "active_tab": "active tab of front window",
        "active_index": "active tab index of front window",
    },
}


class BrowserScriptsMixin:
    def _open_script(self, browser: str, url: str, new_tab: bool) -> str:
        safe_url = self._escape(url)
        app = self._escape(browser)

        if browser == "Safari":
            if new_tab:
                body = [
                    "if (count of windows) = 0 then",
                    f'make new document with properties {{URL:"{safe_url}"}}',
                    "else",
                    "tell front window to set current tab to "
                    f'(make new tab with properties {{URL:"{safe_url}"}})',
                    "end if",
                ]
            else:
                body = [
                    "if (count of windows) = 0 then",
                    f'make new document with properties {{URL:"{safe_url}"}}',
                    "else",
                    f'set URL of current tab of front window to "{safe_url}"',
                    "end if",
                ]
        else:  # Google Chrome
            if new_tab:
                body = [
                    "if (count of windows) = 0 then",
                    "make new window",
                    f'set URL of active tab of front window to "{safe_url}"',
                    "else",
                    f'tell front window to make new tab with properties {{URL:"{safe_url}"}}',
                    "set active tab index of front window to (count of tabs of front window)",
                    "end if",
                ]
            else:
                body = [
                    "if (count of windows) = 0 then",
                    "make new window",
                    "end if",
                    f'set URL of active tab of front window to "{safe_url}"',
                ]

        return "\n".join([f'tell application "{app}"', "activate", *body, "end tell"])

    def _active_tab_script(self, browser: str) -> str:
        app = self._escape(browser)
        dialect = _DIALECT[browser]
        active = dialect["active_tab"]
        title = dialect["tab_title"]

        return "\n".join(
            [
                f'tell application "{app}"',
                'if (count of windows) = 0 then return ""',
                'set u to ""',
                "try",
                f"set u to (URL of {active}) as text",
                "end try",
                'set n to ""',
                "try",
                f"set n to ({title} of {active}) as text",
                "end try",
                "return u & linefeed & n",
                "end tell",
            ]
        )

    def _list_tabs_script(self, browser: str) -> str:
        app = self._escape(browser)
        dialect = _DIALECT[browser]
        title = dialect["tab_title"]
        active_index = dialect["active_index"]

        return "\n".join(
            [
                f'tell application "{app}"',
                'if (count of windows) = 0 then return ""',
                "set activeIdx to 0",
                "try",
                f"set activeIdx to {active_index}",
                "end try",
                "set out to (activeIdx as text) & linefeed",
                "set idx to 0",
                "repeat with t in tabs of front window",
                "set idx to idx + 1",
                'set u to ""',
                "try",
                "set u to (URL of t) as text",
                "end try",
                'set n to ""',
                "try",
                f"set n to ({title} of t) as text",
                "end try",
                "set out to out & (idx as text) & linefeed & u & linefeed & n & "
                f'linefeed & "{TAB_RECORD_SEPARATOR}" & linefeed',
                "end repeat",
                "return out",
                "end tell",
            ]
        )

    def _activate_tab_script(self, browser: str, index: int) -> str:
        app = self._escape(browser)
        dialect = _DIALECT[browser]
        active = dialect["active_tab"]
        title = dialect["tab_title"]
        active_index = dialect["active_index"]
        index = int(index)

        if browser == "Safari":
            select = f"tell front window to set current tab to tab {index}"
        else:
            select = f"set active tab index of front window to {index}"

        return "\n".join(
            [
                f'tell application "{app}"',
                'if (count of windows) = 0 then error "no_window"',
                f'if (count of tabs of front window) < {index} then error "no_tab"',
                select,
                "activate",
                'set u to ""',
                "try",
                f"set u to (URL of {active}) as text",
                "end try",
                'set n to ""',
                "try",
                f"set n to ({title} of {active}) as text",
                "end try",
                f"return ({active_index} as text) & linefeed & u & linefeed & n",
                "end tell",
            ]
        )

    @staticmethod
    def _escape(value: str) -> str:
        return escape_applescript(value)
