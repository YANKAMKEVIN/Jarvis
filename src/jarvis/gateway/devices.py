"""Paired devices: one revocable token per phone, stored hashed.

The file is versioned. A token is shown once, at pairing; only its SHA-256 is
kept, so reading the file never yields a usable credential. Tokens are 256
random bits, which makes a plain (unsalted, fast) hash sufficient.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from jarvis.gateway.paths import write_private

SCHEMA_VERSION = 1
MAX_DEVICES = 8
MAX_NAME_LENGTH = 40
# Persisting every request would rewrite the file constantly.
LAST_SEEN_GRANULARITY_SECONDS = 300.0


class DeviceLimitReached(Exception):
    """Too many paired devices: revoke one before pairing another."""


@dataclass
class Device:
    id: str
    name: str
    token_sha256: str
    created_at: float
    last_seen_at: float | None = None

    def to_public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "created_at": self.created_at,
            "last_seen_at": self.last_seen_at,
        }


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def clean_name(name: object) -> str:
    text = " ".join(str(name).split()) if isinstance(name, str) else ""
    printable = "".join(char for char in text if char.isprintable())
    return printable[:MAX_NAME_LENGTH] or "Appareil"


class DeviceStore:
    """The paired devices, kept in step with the file.

    `jarvis-gateway revoke` runs in another process while the gateway serves:
    every operation first rereads the file if it changed on disk, so a
    revocation takes effect at once and is never overwritten from memory.
    """

    def __init__(self, path: Path, clock: Callable[[], float] | None = None):
        self.path = path
        self._clock = clock if clock is not None else time.time
        self._devices: dict[str, Device] = {}
        self._signature: tuple[int, int, int] | None = None
        self._load()

    def _disk_signature(self) -> tuple[int, int, int] | None:
        try:
            stat = self.path.stat()
        except OSError:
            return None
        return (stat.st_ino, stat.st_mtime_ns, stat.st_size)

    def _sync(self) -> None:
        if self._disk_signature() != self._signature:
            self._load()

    def _load(self) -> None:
        # Whatever happens below, nothing from a previous reading survives it.
        self._devices = {}
        self._signature = self._disk_signature()
        try:
            raw = json.loads(self.path.read_text("utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            self._quarantine()
            return
        devices = migrate(raw)
        if devices is None:
            self._quarantine()
            return
        self._devices = {device.id: device for device in devices}

    def _quarantine(self) -> None:
        """Keep an unreadable file aside instead of overwriting it silently.

        Starting empty is the safe failure: every phone must pair again, and
        no token of unknown provenance is accepted.
        """
        try:
            self.path.replace(self.path.with_name(self.path.name + ".corrupt"))
        except OSError:
            pass
        self._signature = self._disk_signature()

    def _save(self) -> None:
        payload = {
            "version": SCHEMA_VERSION,
            "devices": [asdict(device) for device in self._devices.values()],
        }
        write_private(self.path, json.dumps(payload, indent=2).encode("utf-8"))
        self._signature = self._disk_signature()

    def add(self, name: object) -> tuple[Device, str]:
        """Register a device and return it with its token (shown only once)."""
        self._sync()
        if len(self._devices) >= MAX_DEVICES:
            raise DeviceLimitReached()
        token = secrets.token_urlsafe(32)
        device = Device(
            id=secrets.token_hex(8),
            name=clean_name(name),
            token_sha256=hash_token(token),
            created_at=self._clock(),
        )
        self._devices[device.id] = device
        self._save()
        return device, token

    def authenticate(self, token: object) -> Device | None:
        if not isinstance(token, str) or not token:
            return None
        self._sync()
        digest = hash_token(token)
        found: Device | None = None
        # Compare against every device so timing does not reveal which matched.
        for device in self._devices.values():
            if hmac.compare_digest(device.token_sha256, digest):
                found = device
        if found is None:
            return None
        now = self._clock()
        if found.last_seen_at is None or now - found.last_seen_at >= LAST_SEEN_GRANULARITY_SECONDS:
            found.last_seen_at = now
            self._save()
        return found

    def revoke(self, device_id: str) -> bool:
        self._sync()
        if self._devices.pop(device_id, None) is None:
            return False
        self._save()
        return True

    def list(self) -> list[Device]:
        self._sync()
        return sorted(self._devices.values(), key=lambda device: device.created_at)


def migrate(raw: object) -> list[Device] | None:
    """Read any known schema version; None when the content is not usable."""
    if not isinstance(raw, dict) or raw.get("version") != SCHEMA_VERSION:
        return None
    entries = raw.get("devices")
    if not isinstance(entries, list):
        return None
    devices: list[Device] = []
    for entry in entries:
        device = _device_from(entry)
        if device is None:
            return None
        devices.append(device)
    return devices


def _device_from(entry: object) -> Device | None:
    if not isinstance(entry, dict):
        return None
    identifier, name, digest = entry.get("id"), entry.get("name"), entry.get("token_sha256")
    created, seen = entry.get("created_at"), entry.get("last_seen_at")
    if not (isinstance(identifier, str) and isinstance(name, str) and isinstance(digest, str)):
        return None
    if len(digest) != 64 or not isinstance(created, int | float):
        return None
    if seen is not None and not isinstance(seen, int | float):
        return None
    return Device(identifier, name, digest, float(created), None if seen is None else float(seen))
