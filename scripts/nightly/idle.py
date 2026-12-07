"""Decide whether the nightly run may drive the keyboard, the mouse and apps."""

from __future__ import annotations

import re
import subprocess
import sys

# Smoke groups that take the controls of the Mac (see REQUIRES in smoke/core.py).
UI_GROUPS = ("mouse", "textedit", "screenshot", "apps", "safari", "whatsapp", "vision_click")
IDLE_SECONDS_REQUIRED = 600.0


def parse_idle(ioreg_output: str) -> float | None:
    """Seconds since the last keyboard or mouse event, from `ioreg -c IOHIDSystem`."""
    match = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', ioreg_output)
    return int(match.group(1)) / 1_000_000_000 if match else None


def idle_seconds() -> float | None:
    """None when it cannot be measured (not a Mac, ioreg failed)."""
    if sys.platform != "darwin":
        return None
    try:
        proc = subprocess.run(
            ["ioreg", "-c", "IOHIDSystem"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parse_idle(proc.stdout)


def ui_allowed(mode: str, idle: float | None, required: float = IDLE_SECONDS_REQUIRED) -> bool:
    """auto: only when measurably idle long enough; unknown idle time means in use."""
    if mode == "always":
        return True
    if mode == "never":
        return False
    return idle is not None and idle >= required
