"""Addresses a phone can reach this Mac on: home network and Tailscale."""

from __future__ import annotations

import ipaddress
import shutil
import socket
import subprocess
from collections.abc import Callable

TAILSCALE_NETWORK = ipaddress.ip_network("100.64.0.0/10")
TAILSCALE_PATHS = (
    "tailscale",
    "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
    "/usr/local/bin/tailscale",
    "/opt/homebrew/bin/tailscale",
)


def is_tailscale_address(address: str) -> bool:
    try:
        return ipaddress.ip_address(address) in TAILSCALE_NETWORK
    except ValueError:
        return False


def lan_address() -> str | None:
    """The address of the interface that routes outward; nothing is sent."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))  # TEST-NET-1: never routed, no packet for UDP
        address = probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()
    return address if isinstance(address, str) and not address.startswith("127.") else None


def tailscale_address(run: Callable[[list[str]], str] | None = None) -> str | None:
    runner = run if run is not None else _run
    for candidate in TAILSCALE_PATHS:
        binary = shutil.which(candidate)
        if binary is None:
            continue
        try:
            output = runner([binary, "ip", "-4"])
        except (OSError, subprocess.SubprocessError):
            continue
        for line in output.splitlines():
            if is_tailscale_address(line.strip()):
                return line.strip()
    return None


def _run(command: list[str]) -> str:
    completed = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
    return completed.stdout


def reachable_hosts(
    lan: Callable[[], str | None] = lan_address,
    tailscale: Callable[[], str | None] = tailscale_address,
) -> list[str]:
    """Tailscale first (works everywhere), then the home network, no duplicates."""
    hosts: list[str] = []
    for address in (tailscale(), lan()):
        if address and address not in hosts:
            hosts.append(address)
    return hosts
