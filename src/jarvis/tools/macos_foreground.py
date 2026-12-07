"""Checks that an application Jarvis opened really came to the front.

Since macOS 14 an app launched by a process that is not itself in the
foreground (the gateway serving a phone, a background agent) starts behind
the current window. `open -a` still exits with 0, so its exit code alone
cannot be reported as "opened".
"""

import re
import subprocess
import time

from jarvis.tools.applescript import escape_applescript

FOREGROUND_OBSERVATION_ATTEMPTS = 5
FOREGROUND_OBSERVATION_INTERVAL_SECONDS = 0.2
_BUNDLE_ID = re.compile(r'"CFBundleIdentifier"\s*=\s*"([^"]+)"')


def _output(command: list[str]) -> str | None:
    """Standard output of a read-only system query, or None when it cannot be had."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


class AppForegroundMixin:
    """Foreground observation and activation. Mixed into MacOSTools."""

    @staticmethod
    def _bundle_id(app_name: str) -> str | None:
        # A Launch Services lookup: it neither starts the app nor talks to it.
        return _output(["osascript", "-e", f'id of application "{escape_applescript(app_name)}"'])

    @staticmethod
    def _frontmost_bundle_id() -> str | None:
        front = _output(["lsappinfo", "front"])
        if front is None:
            return None
        info = _output(["lsappinfo", "info", "-only", "bundleid", front])
        match = _BUNDLE_ID.search(info or "")
        return match.group(1) if match else None

    def _observe_frontmost(self, bundle_id: str) -> bool | None:
        """True once the app is in front, False if it never gets there, None when macOS will not say."""
        for attempt in range(FOREGROUND_OBSERVATION_ATTEMPTS):
            front = self._frontmost_bundle_id()
            if front is None:
                return None
            if front.lower() == bundle_id.lower():
                return True
            if attempt < FOREGROUND_OBSERVATION_ATTEMPTS - 1:
                time.sleep(FOREGROUND_OBSERVATION_INTERVAL_SECONDS)
        return False

    def bring_app_forward(self, app_name: str) -> bool | None:
        """Make sure an opened app is in front; None when its state cannot be observed."""
        bundle_id = self._bundle_id(app_name)
        if bundle_id is None:
            return None
        observed = self._observe_frontmost(bundle_id)
        if observed is not False:
            return observed
        # Started behind the current window: ask the app itself to come forward, once.
        _output(
            ["osascript", "-e", f'tell application "{escape_applescript(app_name)}" to activate']
        )
        return self._observe_frontmost(bundle_id)
