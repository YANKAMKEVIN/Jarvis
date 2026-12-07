"""Run the gateway against the real Jarvis runtime until interrupted."""

from __future__ import annotations

import asyncio
import os
import signal
from collections.abc import Callable
from pathlib import Path

from aiohttp import web

from jarvis.gateway import network
from jarvis.gateway.backend import Backend, RegistryBackend
from jarvis.gateway.devices import DeviceStore
from jarvis.gateway.pairing import PairingCodes
from jarvis.gateway.server import create_app
from jarvis.gateway.service import GatewayService
from jarvis.gateway.tls import TlsIdentity, load_or_create

Printer = Callable[[str], None]

# Only what the planner needs; never the whole file.
ENVIRONMENT_KEYS = frozenset(
    {
        "GOOGLE_API_KEY",
        "JARVIS_PLANNER_BACKEND",
        "JARVIS_PLANNER_MODEL",
        "JARVIS_GEMINI_PLANNER_MODEL",
        "JARVIS_PLANNER_NUM_CTX",
        "JARVIS_PLANNER_TIMEOUT",
        "JARVIS_LLM_MODEL",
    }
)


def environment_files() -> list[Path]:
    return [
        Path.home() / "Library/Application Support/Jarvis/desktop.env",
        Path(__file__).resolve().parents[3] / ".env",
    ]


def load_environment(paths: list[Path] | None = None) -> None:
    """Same precedence as the desktop app: terminal, desktop.env, repo .env."""
    try:
        from dotenv import dotenv_values
    except ImportError:
        return
    for path in paths if paths is not None else environment_files():
        if not path.is_file():
            continue
        for key, value in dotenv_values(path, interpolate=False).items():
            if key in ENVIRONMENT_KEYS and value is not None:
                os.environ.setdefault(key, value)


async def start_site(
    backend: Backend,
    directory: Path,
    identity: TlsIdentity,
    host: str,
    port: int,
    server_name: str,
) -> tuple[web.AppRunner, GatewayService]:
    """Start serving; the caller owns shutdown (runner.cleanup, service.aclose)."""
    service = GatewayService(backend)
    app = create_app(
        service,
        DeviceStore(directory / "devices.json"),
        PairingCodes(directory / "pairing.json"),
        server_name=server_name,
    )
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, host, port, ssl_context=identity.server_context())
    await site.start()
    return runner, service


async def run(directory: Path, host: str, port: int, out: Printer) -> None:
    from jarvis.gateway.cli import server_name, show_pairing
    from jarvis.live.registry import create_live_registry

    registry = create_live_registry()
    identity = load_or_create(directory)
    site, service = await start_site(
        RegistryBackend.create(registry), directory, identity, host, port, server_name()
    )
    out(f"Passerelle Jarvis demarree sur le port {port}.")
    if not DeviceStore(directory / "devices.json").list():
        show_pairing(directory, port, network.reachable_hosts(), out)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop.set)
    try:
        await stop.wait()
    finally:
        await site.cleanup()
        await service.aclose()
        await registry.aclose()


def serve(directory: Path, host: str, port: int, out: Printer) -> int:
    load_environment()
    asyncio.run(run(directory, host, port, out))
    return 0
