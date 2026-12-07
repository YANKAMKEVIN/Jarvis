"""Smoke test plumbing: results, permissions, independent observations and tool calls."""

import asyncio
import ctypes
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SMOKE_TEXT = "Jarvis smoke test 42"


SAFARI_URL = "https://example.com/"


class CheckFailed(Exception):
    pass


class Skipped(Exception):
    pass


@dataclass
class StepResult:
    group: str
    name: str
    status: str  # pass | fail | skip
    detail: str = ""
    duration_ms: int = 0


@dataclass
class Context:
    tools: dict
    workdir: Path
    perms: dict = field(default_factory=dict)
    results: list[StepResult] = field(default_factory=list)
    # The live ToolRegistry behind tools: planner tool set and missions.
    registry: Any = None


# --- macOS permissions -------------------------------------------------------


def permissions() -> dict[str, bool]:
    """TCC grants of the *responsible* app (Terminal, iTerm, Claude...)."""
    ax = ctypes.cdll.LoadLibrary(
        "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
    )
    ax.AXIsProcessTrusted.restype = ctypes.c_bool
    cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
    return {
        "accessibility": bool(ax.AXIsProcessTrusted()),
        "screen_recording": bool(cg.CGPreflightScreenCaptureAccess()),
        # Locked screen: keystrokes would land in the login window.
        "screen_unlocked": _screen_unlocked(),
    }


def _screen_unlocked() -> bool:
    try:
        return frontmost_app() != "loginwindow"
    except Exception:
        return False


# Groups that cannot work without a given permission are skipped, so a
# missing grant is never mistaken for a Jarvis regression.
REQUIRES = {
    "mouse": ("accessibility", "screen_unlocked"),
    "textedit": ("accessibility", "screen_unlocked"),
    "screenshot": ("screen_recording", "screen_unlocked"),
    "apps": ("screen_unlocked",),
    "safari": ("screen_unlocked",),
    "whatsapp": ("accessibility", "screen_unlocked"),
    "vision_click": ("accessibility", "screen_unlocked"),
}


# --- independent observation helpers (never go through Jarvis) -------------


def sh(*args: str, check: bool = True) -> str:
    proc = subprocess.run(args, capture_output=True, text=True, timeout=20)
    if check and proc.returncode != 0:
        raise CheckFailed(f"{args[0]} a echoue : {proc.stderr.strip()}")
    return proc.stdout.strip()


def osascript(script: str, check: bool = True) -> str:
    return sh("osascript", "-e", script, check=check)


def system_volume() -> int:
    return int(osascript("output volume of (get volume settings)"))


def pbpaste() -> str:
    return sh("pbpaste")


def pbcopy(text: str) -> None:
    subprocess.run(["pbcopy"], input=text, text=True, check=True, timeout=10)


def frontmost_app() -> str:
    asn = sh("lsappinfo", "front")
    out = sh("lsappinfo", "info", "-only", "name", asn)
    # Output looks like: "LSDisplayName"="TextEdit"
    return out.split("=", 1)[-1].strip().strip('"')


def app_running(name: str) -> bool:
    return osascript(f'application "{name}" is running') == "true"


def wait_until(predicate, timeout: float = 5.0, interval: float = 0.2) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if predicate():
                return True
        except Exception:
            pass
        time.sleep(interval)
    return False


def expect(condition: object, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


# --- Jarvis tool invocation -------------------------------------------------


def call(ctx: Context, tool: str, *args, **kwargs) -> dict:
    result = asyncio.run(ctx.tools[tool](*args, **kwargs))
    if not isinstance(result, dict):
        raise CheckFailed(f"{tool} n'a pas renvoye un dict : {result!r}")
    return result


def call_ok(ctx: Context, tool: str, *args, **kwargs) -> dict:
    result = call(ctx, tool, *args, **kwargs)
    expect(
        result.get("ok") is True,
        f"{tool} -> ok=false ({result.get('error_code')}) : {result.get('message')}",
    )
    return result


def confirm_as_user(ctx: Context, token: str) -> dict:
    """Confirm a prepared action the way the product allows it: after the user spoke.

    confirm_action is first called with nobody having spoken, and must be
    refused with the token left pending (a model cannot confirm on its own).
    The user's turn is then recorded, as the voice runtime does on a
    transcript, and the same token must confirm.
    """
    refused = call(ctx, "confirm_action", token)
    expect(
        refused.get("error_code") == "confirmation_needs_user_turn",
        f"confirm_action accepte sans tour de l'utilisateur : {refused}",
    )
    ctx.registry.note_user_turn()
    return call_ok(ctx, "confirm_action", token)


def _check_png(path: Path) -> None:
    expect(path.exists(), f"{path} absent")
    expect(path.stat().st_size > 1000, f"{path} trop petit ({path.stat().st_size} o)")
    expect(path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", f"{path} n'est pas un PNG")
