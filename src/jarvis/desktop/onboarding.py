"""First-launch permission onboarding for the desktop app.

macOS only grants TCC permissions when the matching API is first exercised, so
without guidance the user meets Microphone, Calendar, Reminders and Automation
prompts scattered across their first few sentences. This module gathers them
into one explained first-run walkthrough, one permission per step: what Jarvis
will ask for, why, the current status, a button to request what can be requested
programmatically, and a deep link to the right System Settings pane for the
rest. Only the microphone matters up front; every other step can wait until its
first use.

The logic is split so it stays testable off a real Mac:
- needs_onboarding / mark_done persist a version in QSettings (pure).
- permission_items merges the permission specs with an injected status
  snapshot (pure); onboarding_steps orders them into the walkthrough (pure).
- default_snapshot / request_permission / open_settings are the native,
  best-effort side (never raise); the dialog takes them injected so tests pass
  fakes and never touch TCC.
"""

from __future__ import annotations

from dataclasses import dataclass

# Bump when the set of onboarding permissions changes so returning users see the
# screen again for the new item.
ONBOARDING_VERSION = 1
_SETTINGS_KEY = "onboarding/version"

_SETTINGS_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_"


@dataclass(frozen=True)
class PermissionSpec:
    key: str
    title: str
    why: str
    pane: str  # System Settings privacy pane suffix
    requestable: bool  # can be triggered programmatically (else: manual toggle)

    @property
    def settings_url(self) -> str:
        return _SETTINGS_PANE + self.pane


# Order shown to the user: the voice/agenda core first, system control last.
PERMISSIONS: tuple[PermissionSpec, ...] = (
    PermissionSpec(
        "microphone",
        "Microphone",
        "Pour vous entendre quand vous activez le vocal. Le micro ne s'ouvre "
        "que pendant une session vocale.",
        "Microphone",
        False,
    ),
    PermissionSpec(
        "calendar",
        "Calendrier",
        "Pour lire votre agenda et proposer des créneaux, uniquement à votre demande.",
        "Calendars",
        True,
    ),
    PermissionSpec(
        "reminders",
        "Rappels",
        "Pour lire et créer des rappels, uniquement à votre demande.",
        "Reminders",
        True,
    ),
    PermissionSpec(
        "automation",
        "Automatisation",
        "Pour piloter d'autres apps (Mail, WhatsApp, Calendrier...) afin "
        "d'exécuter ce que vous demandez.",
        "Automation",
        False,
    ),
    PermissionSpec(
        "accessibility",
        "Accessibilité",
        "Pour contrôler les fenêtres, le clavier et la souris quand une action le nécessite.",
        "Accessibility",
        False,
    ),
    PermissionSpec(
        "screen_recording",
        "Enregistrement de l'écran",
        "Pour lire ou décrire votre écran quand vous le demandez.",
        "ScreenCapture",
        True,
    ),
)


def needs_onboarding(settings) -> bool:
    """True until the user has gone through the current onboarding version."""
    try:
        seen = settings.value(_SETTINGS_KEY)
    except Exception:
        return False
    try:
        return int(seen) < ONBOARDING_VERSION
    except (TypeError, ValueError):
        return True


def mark_done(settings) -> None:
    try:
        settings.setValue(_SETTINGS_KEY, ONBOARDING_VERSION)
    except Exception:
        pass


def permission_items(snapshot: dict | None = None) -> list[dict]:
    """Display rows merging each permission spec with its status.

    status is True (granted), False (to authorize) or None (unknown — e.g. a
    grant macOS does not let us read, such as Automation). snapshot maps a
    permission key to that tri-state; missing keys are unknown.
    """
    snapshot = snapshot or {}
    rows = []
    for spec in PERMISSIONS:
        status = snapshot.get(spec.key)
        rows.append(
            {
                "key": spec.key,
                "title": spec.title,
                "why": spec.why,
                "requestable": spec.requestable,
                "settings_url": spec.settings_url,
                "status": status,
                "status_text": (
                    "accordé"
                    if status is True
                    else "à autoriser"
                    if status is False
                    else "au premier usage"
                ),
            }
        )
    return rows


# The only permission the voice needs from the first sentence.
ESSENTIAL = "microphone"


def onboarding_steps(snapshot: dict | None = None) -> list[dict]:
    """Walkthrough steps: the microphone first, then what can wait, then a recap.

    Each permission step is its display row plus `essential` and a `note` that
    tells whether it is needed now or only asked at first use. The last step has
    key "done" and carries no permission.
    """
    rows = permission_items(snapshot)
    rows.sort(key=lambda row: row["key"] != ESSENTIAL)  # stable: keeps the declared order
    steps = []
    for row in rows:
        essential = row["key"] == ESSENTIAL
        steps.append(
            {
                **row,
                "essential": essential,
                "note": (
                    "Déjà accordé."
                    if row["status"] is True
                    else "Indispensable pour parler à Jarvis. macOS le demande au premier démarrage du vocal."
                    if essential
                    else "Peut attendre : plus tard, au premier usage."
                ),
            }
        )
    steps.append({"key": "done", "title": "Tout est prêt", "essential": False, "note": ""})
    return steps


def step_caption(index: int, steps: list[dict]) -> str:
    """« Étape 2 sur 7 · Calendrier » for the progress line."""
    return f"Étape {index + 1} sur {len(steps)} · {steps[index]['title']}"


# --- native, best-effort side (never raises) -------------------------------


def _accessibility_granted() -> bool | None:
    try:
        import ctypes

        ax = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
        )
        ax.AXIsProcessTrusted.restype = ctypes.c_bool
        return bool(ax.AXIsProcessTrusted())
    except Exception:
        return None


def _screen_recording_granted() -> bool | None:
    try:
        import ctypes

        cg = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
        )
        cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        return bool(cg.CGPreflightScreenCaptureAccess())
    except Exception:
        return None


def _eventkit_granted(entity: int) -> bool | None:
    try:
        import EventKit  # type: ignore

        from jarvis.tools.eventkit_calendar import AUTHORIZED_STATUSES

        status = int(EventKit.EKEventStore.authorizationStatusForEntityType_(entity))
        return status in AUTHORIZED_STATUSES
    except Exception:
        return None


def default_snapshot() -> dict:
    """Best-effort current status of each permission. Never raises.

    Microphone and Automation have no readable preflight here, so they stay
    unknown (None) and are presented as "asked at first use".
    """
    return {
        "accessibility": _accessibility_granted(),
        "screen_recording": _screen_recording_granted(),
        "calendar": _eventkit_granted(0),
        "reminders": _eventkit_granted(1),
        "microphone": None,
        "automation": None,
    }


def open_settings(url: str) -> bool:
    """Open a System Settings privacy pane. Returns whether it was attempted."""
    try:
        import subprocess

        subprocess.run(["open", url], check=False, timeout=5)
        return True
    except Exception:
        return False


def request_permission(key: str) -> bool:
    """Trigger the TCC prompt for a requestable permission, best effort.

    Calendar, Reminders and Screen Recording can be requested programmatically;
    the rest (Microphone, Automation, Accessibility) only prompt from their own
    API path or a manual toggle, so those open the System Settings pane instead.
    Returns whether a request/open was attempted. Never raises.
    """
    try:
        if key in ("calendar", "reminders"):
            import EventKit  # type: ignore

            entity = 0 if key == "calendar" else 1
            store = EventKit.EKEventStore.alloc().init()
            # Fire and forget: the system shows the prompt; the result is read
            # back later through default_snapshot / the calendar tools.
            store.requestAccessToEntityType_completion_(entity, lambda granted, error: None)
            return True
        if key == "screen_recording":
            import ctypes

            cg = ctypes.cdll.LoadLibrary(
                "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
            )
            cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
            cg.CGRequestScreenCaptureAccess()
            return True
    except Exception:
        return False
    # Microphone / Automation / Accessibility: send the user to the pane.
    spec = {spec.key: spec for spec in PERMISSIONS}.get(key)
    return open_settings(spec.settings_url) if spec is not None else False


# --- Qt dialog (imported lazily so the logic above needs no PySide6) --------


_STATUS_CHIP = {True: "#7fd1a6", False: "#e8b971", None: "#8fa6bd"}


# Re-exported last: the dialog module imports the names defined above.
from jarvis.desktop.onboarding_dialog import make_onboarding_dialog  # noqa: E402, F401
