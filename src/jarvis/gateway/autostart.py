"""Start the gateway with the Mac: a launchd agent that also restarts it after a crash.

jarvis-gateway autostart install     write the agent and start it now
jarvis-gateway autostart uninstall   stop it and remove the agent
jarvis-gateway autostart status      installed? running?

The agent lives in the user's session (gui domain), because Jarvis drives apps
on screen. It runs the same interpreter that installed it.
"""

from __future__ import annotations

import os
import plistlib
import socket
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

LAUNCHD_LABEL = "com.jarvis.gateway"
LOG_FILE = "gateway.log"
RESTART_DELAY_SECONDS = 10
COMMAND_TIMEOUT_SECONDS = 15
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"

Printer = Callable[[str], None]
Runner = Callable[[Sequence[str]], int]


@dataclass(frozen=True)
class AutostartPlan:
    """Everything the agent depends on, resolved once so tests can pin it."""

    python: Path
    port: int
    home: Path
    uid: int
    source_root: Path

    @classmethod
    def current(cls, port: int) -> AutostartPlan:
        return cls(
            python=Path(sys.executable),
            port=port,
            home=Path.home(),
            uid=os.getuid(),
            source_root=Path(__file__).resolve().parents[3],
        )

    @property
    def plist_path(self) -> Path:
        return self.home / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"

    @property
    def log_path(self) -> Path:
        return self.home / "Library" / "Logs" / "Jarvis" / LOG_FILE

    @property
    def domain(self) -> str:
        return f"gui/{self.uid}"

    @property
    def service(self) -> str:
        return f"{self.domain}/{LAUNCHD_LABEL}"


def agent_definition(plan: AutostartPlan) -> dict[str, object]:
    working_directory = plan.source_root if plan.source_root.is_dir() else plan.home
    return {
        "Label": LAUNCHD_LABEL,
        "ProgramArguments": [
            str(plan.python),
            "-m",
            "jarvis.gateway",
            "serve",
            "--port",
            str(plan.port),
        ],
        "RunAtLoad": True,
        # Restart after a crash, but stay down after a clean stop (uninstall, logout).
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": RESTART_DELAY_SECONDS,
        "ProcessType": "Interactive",
        "WorkingDirectory": str(working_directory),
        "StandardOutPath": str(plan.log_path),
        "StandardErrorPath": str(plan.log_path),
        "EnvironmentVariables": {"PATH": SYSTEM_PATH, "PYTHONUNBUFFERED": "1"},
    }


def run_command(command: Sequence[str]) -> int:
    """Exit code of a system command; 127 when it cannot run at all."""
    try:
        completed = subprocess.run(
            list(command),
            capture_output=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 127
    return completed.returncode


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def write_agent(plan: AutostartPlan) -> None:
    plan.plist_path.parent.mkdir(parents=True, exist_ok=True)
    plan.log_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = plan.plist_path.with_name(plan.plist_path.name + ".tmp")
    temporary.write_bytes(plistlib.dumps(agent_definition(plan)))
    os.chmod(temporary, 0o644)
    os.replace(temporary, plan.plist_path)


def is_running(plan: AutostartPlan, runner: Runner = run_command) -> bool:
    return runner(["launchctl", "print", plan.service]) == 0


def install(
    plan: AutostartPlan,
    out: Printer,
    runner: Runner = run_command,
    busy: Callable[[int], bool] = port_in_use,
    platform: str | None = None,
) -> int:
    if (platform or sys.platform) != "darwin":
        out("Le demarrage automatique n'existe que sur macOS.")
        return 1
    already_ours = is_running(plan, runner)
    if not already_ours and busy(plan.port):
        out(
            f"Le port {plan.port} est deja utilise : arretez d'abord la passerelle lancee "
            "a la main (Ctrl+C dans son Terminal), puis relancez cette commande."
        )
        return 1
    write_agent(plan)
    if already_ours:
        runner(["launchctl", "bootout", plan.service])
    if runner(["launchctl", "bootstrap", plan.domain, str(plan.plist_path)]) != 0:
        out("macOS a refuse de charger l'agent. Details : " + str(plan.log_path))
        return 1
    out("La passerelle demarre maintenant avec le Mac et se relance toute seule.")
    out(f"Journal : {plan.log_path}")
    return 0


def uninstall(
    plan: AutostartPlan,
    out: Printer,
    runner: Runner = run_command,
    platform: str | None = None,
) -> int:
    if (platform or sys.platform) != "darwin":
        out("Le demarrage automatique n'existe que sur macOS.")
        return 1
    runner(["launchctl", "bootout", plan.service])
    try:
        plan.plist_path.unlink()
    except FileNotFoundError:
        out("Le demarrage automatique n'etait pas installe.")
        return 0
    out("Demarrage automatique retire : la passerelle ne se lance plus toute seule.")
    return 0


def status(
    plan: AutostartPlan,
    out: Printer,
    runner: Runner = run_command,
    platform: str | None = None,
) -> int:
    if (platform or sys.platform) != "darwin":
        out("Le demarrage automatique n'existe que sur macOS.")
        return 1
    if not plan.plist_path.is_file():
        out("Demarrage automatique : non installe (jarvis-gateway autostart install).")
        return 1
    if is_running(plan, runner):
        out("Demarrage automatique : installe, passerelle chargee.")
        return 0
    out("Demarrage automatique : installe mais non charge. Relancez l'installation.")
    return 1
