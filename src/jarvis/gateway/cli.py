"""`jarvis-gateway`: serve the phone gateway, pair and revoke devices.

jarvis-gateway serve      start the gateway (shows a QR code if no phone is paired)
jarvis-gateway pair       show a new pairing QR code (valid five minutes)
jarvis-gateway devices    list paired phones
jarvis-gateway revoke ID  unpair a phone
jarvis-gateway autostart  install, uninstall or check the start-with-the-Mac agent
"""

from __future__ import annotations

import argparse
import datetime
import os
import socket
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from jarvis.gateway import network
from jarvis.gateway.devices import DeviceStore
from jarvis.gateway.pairing import CODE_TTL_SECONDS, PairingCodes, pairing_uri
from jarvis.gateway.paths import ensure_private_dir, gateway_dir
from jarvis.gateway.tls import load_or_create

DEFAULT_PORT = 8765
PORT_ENV = "JARVIS_GATEWAY_PORT"
DEVICES_FILE = "devices.json"
PAIRING_FILE = "pairing.json"

Printer = Callable[[str], None]


def default_port() -> int:
    try:
        return int(os.environ.get(PORT_ENV, ""))
    except ValueError:
        return DEFAULT_PORT


def server_name() -> str:
    return socket.gethostname().split(".")[0] or "Mac"


def render_qr(uri: str) -> str:
    """The QR code as terminal text; empty when the QR library is missing."""
    try:
        import io

        import segno
    except ImportError:
        return ""
    buffer = io.StringIO()
    segno.make(uri, error="m").terminal(out=buffer, compact=True, border=2)
    return buffer.getvalue()


def show_pairing(
    directory: Path, port: int, hosts: list[str], out: Printer, link: bool = False
) -> int:
    if not hosts:
        out("Aucune adresse reseau trouvee : connectez le Mac au Wi-Fi ou a Tailscale.")
        return 1
    identity = load_or_create(directory)
    code = PairingCodes(directory / PAIRING_FILE).issue()
    uri = pairing_uri(hosts, port, identity.fingerprint, code, server_name())
    qr = render_qr(uri)
    if qr:
        out(qr)
    out("Scannez ce code avec l'app Jarvis sur votre telephone.")
    out(f"Valable {int(CODE_TTL_SECONDS // 60)} minutes, une seule fois.")
    if link or not qr:
        # The link holds the one-time code: only shown when asked for or without a QR code.
        out(f"Lien d'appairage : {uri}")
    out("Adresses : " + ", ".join(f"{host}:{port}" for host in hosts))
    return 0


def show_devices(directory: Path, out: Printer) -> int:
    devices = DeviceStore(directory / DEVICES_FILE).list()
    if not devices:
        out("Aucun telephone appaire.")
        return 0
    for device in devices:
        seen = (
            datetime.datetime.fromtimestamp(device.last_seen_at).strftime("%d/%m/%Y %H:%M")
            if device.last_seen_at
            else "jamais"
        )
        out(f"{device.id}  {device.name}  (vu : {seen})")
    return 0


def revoke_device(directory: Path, device_id: str, out: Printer) -> int:
    if DeviceStore(directory / DEVICES_FILE).revoke(device_id):
        out("Telephone revoque : il devra etre appaire a nouveau.")
        return 0
    out("Aucun telephone avec cet identifiant.")
    return 1


def run_autostart(action: str, port: int, out: Printer) -> int:
    from jarvis.gateway import autostart

    plan = autostart.AutostartPlan.current(port)
    if action == "install":
        return autostart.install(plan, out)
    if action == "uninstall":
        return autostart.uninstall(plan, out)
    return autostart.status(plan, out)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jarvis-gateway", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="demarre la passerelle")
    serve.add_argument("--host", default="0.0.0.0", help="interface d'ecoute")
    serve.add_argument("--port", type=int, default=default_port())
    serve.add_argument("--demo", action="store_true", help="Jarvis scripte, ne touche a rien")
    pair = commands.add_parser("pair", help="affiche un QR code d'appairage")
    pair.add_argument("--port", type=int, default=default_port())
    pair.add_argument("--link", action="store_true", help="affiche aussi le lien d'appairage")
    commands.add_parser("devices", help="liste les telephones appaires")
    revoke = commands.add_parser("revoke", help="revoque un telephone")
    revoke.add_argument("device_id")
    autostart = commands.add_parser("autostart", help="demarrage automatique avec le Mac")
    autostart.add_argument("action", choices=("install", "uninstall", "status"))
    autostart.add_argument("--port", type=int, default=default_port())
    return parser


def main(argv: Sequence[str] | None = None, out: Printer = print) -> int:
    args = build_parser().parse_args(argv)
    directory = ensure_private_dir(gateway_dir())
    if args.command == "pair":
        return show_pairing(directory, args.port, network.reachable_hosts(), out, link=args.link)
    if args.command == "devices":
        return show_devices(directory, out)
    if args.command == "revoke":
        return revoke_device(directory, args.device_id, out)
    if args.command == "autostart":
        return run_autostart(args.action, args.port, out)
    from jarvis.gateway.runner import serve

    return serve(directory, args.host, args.port, out, demo=args.demo)


if __name__ == "__main__":
    sys.exit(main())
