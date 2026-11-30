"""Build the launchd agent that runs the nightly qualification on the user's Mac."""

from __future__ import annotations

import plistlib
from pathlib import Path

LABEL = "com.jarvis.qa-nightly"


def agent_path(home: Path) -> Path:
    return home / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def build_plist(
    *, python: str, script: Path, repo: Path, out_dir: Path, hour: int, minute: int
) -> bytes:
    """launchd plist running `python script run --out out_dir` every day at hour:minute."""
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("Heure invalide : attendu 0-23 et 0-59.")
    payload = {
        "Label": LABEL,
        "ProgramArguments": [python, str(script), "run", "--out", str(out_dir)],
        "WorkingDirectory": str(repo),
        "EnvironmentVariables": {"PYTHONPATH": str(repo / "src")},
        "StartCalendarInterval": {"Hour": hour, "Minute": minute},
        "StandardOutPath": str(out_dir / "launchd.log"),
        "StandardErrorPath": str(out_dir / "launchd.log"),
        # Never relaunch a failed run in a loop: one attempt per scheduled time.
        "KeepAlive": False,
        "RunAtLoad": False,
        "LowPriorityIO": True,
        "ProcessType": "Background",
    }
    return plistlib.dumps(payload)
