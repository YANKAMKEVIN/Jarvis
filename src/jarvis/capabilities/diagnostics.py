"""Self-check: report which capabilities and permissions are available.

Read-only. Each check is a callable returning (ok, detail); defaults probe the
real system (TCC grants, vision toggle, local model, IMAP config) but every
check is injectable so the capability is fully testable offline.
"""

from __future__ import annotations

from collections.abc import Callable

from jarvis.capabilities.results import ToolResult

Check = Callable[[], "tuple[bool, str]"]


class DiagnosticsCapability:
    def __init__(self, checks: dict[str, Check] | None = None):
        self._checks = checks if checks is not None else _default_checks()

    def self_check(self) -> ToolResult:
        results: dict[str, dict] = {}
        missing: list[str] = []
        for name, check in self._checks.items():
            try:
                ok, detail = check()
            except Exception as error:
                ok, detail = False, f"erreur : {error}"
            results[name] = {"ok": bool(ok), "detail": detail}
            if not ok:
                missing.append(name)

        available = [n for n in results if results[n]["ok"]]
        if missing:
            message = (
                f"{len(available)} capacite(s) disponible(s). A verifier : {', '.join(missing)}."
            )
        else:
            message = f"Tout est operationnel ({len(available)} verifications OK)."

        from jarvis.version import jarvis_version

        return ToolResult.success(
            action="self_check",
            message=f"Jarvis {jarvis_version()}. " + message,
            version=jarvis_version(),
            checks=results,
            available=available,
            missing=missing,
        )


def _default_checks() -> dict[str, Check]:
    return {
        "accessibility": _accessibility,
        "screen_recording": _screen_recording,
        "vision": _vision,
        "local_model": _local_model,
        "imap_mail": _imap,
        "live_settings": _live_settings,
    }


def _live_settings() -> tuple[bool, str]:
    from jarvis.live.config import live_config_warnings

    warnings = live_config_warnings()
    return (not warnings), ("; ".join(warnings) if warnings else "reglages valides")


def _accessibility() -> tuple[bool, str]:
    import ctypes

    ax = ctypes.cdll.LoadLibrary(
        "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
    )
    ax.AXIsProcessTrusted.restype = ctypes.c_bool
    ok = bool(ax.AXIsProcessTrusted())
    return ok, "accorde" if ok else "a autoriser dans Confidentialite > Accessibilite"


def _screen_recording() -> tuple[bool, str]:
    import ctypes

    cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
    ok = bool(cg.CGPreflightScreenCaptureAccess())
    return ok, "accorde" if ok else "a autoriser dans Confidentialite > Enregistrement de l'ecran"


def _vision() -> tuple[bool, str]:
    from jarvis.live.config import is_vision_enabled

    ok = is_vision_enabled()
    return ok, "activee" if ok else "desactivee (JARVIS_VISION_ENABLED=1 pour l'activer)"


def _local_model() -> tuple[bool, str]:
    import socket
    from urllib.parse import urlparse

    from jarvis.config import get_ollama_url

    parsed = urlparse(get_ollama_url())
    host, port = parsed.hostname or "localhost", parsed.port or 11434
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True, (
                f"Ollama repond sur le port {port}"
                if host in {"localhost", "127.0.0.1"}
                else f"Ollama repond sur {host}:{port}"
            )
    except Exception:
        return False, "Ollama injoignable (lance Ollama pour le planner/local)"


def _imap() -> tuple[bool, str]:
    from jarvis.tools.imap_mail import ImapMailReader

    ok = ImapMailReader().configured()
    return ok, "configure" if ok else "non configure (JARVIS_IMAP_HOST / JARVIS_IMAP_USER)"
