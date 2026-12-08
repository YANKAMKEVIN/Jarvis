"""Addresses a phone can reach this Mac on: home network and Tailscale."""

from __future__ import annotations

import asyncio
import ipaddress
import shutil
import socket
import subprocess
import time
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


class AddressBook:
    """The Mac's current addresses, looked up off the event loop and at most once a minute.

    The home router can give the Mac another address overnight: a paired phone learns the new
    one from here, through Tailscale, instead of having to pair again.
    """

    def __init__(
        self,
        lookup: Callable[[], list[str]] = reachable_hosts,
        ttl_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._lookup = lookup
        self._ttl = ttl_seconds
        self._clock = clock
        self._hosts: list[str] | None = None
        self._looked_up_at = 0.0

    async def current(self) -> list[str]:
        now = self._clock()
        if self._hosts is None or now - self._looked_up_at >= self._ttl:
            self._hosts = await asyncio.to_thread(self._lookup)
            self._looked_up_at = now
        return list(self._hosts)
