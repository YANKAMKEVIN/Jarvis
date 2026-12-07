"""Where the gateway keeps its files (devices, pairing code, TLS identity)."""

from __future__ import annotations

import os
from pathlib import Path

GATEWAY_DIR_ENV = "JARVIS_GATEWAY_DIR"


def gateway_dir() -> Path:
    override = os.environ.get(GATEWAY_DIR_ENV)
    if override:
        return Path(override)
    return Path.home() / "Library" / "Application Support" / "Jarvis" / "gateway"


def ensure_private_dir(path: Path) -> Path:
    """Create path readable by its owner only (tokens and keys live here)."""
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def write_private(path: Path, data: bytes) -> None:
    """Atomic owner-only write: a crash never leaves a half-written file."""
    ensure_private_dir(path.parent)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
