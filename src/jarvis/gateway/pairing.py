"""One-time pairing code, shared between `pair` (CLI or app) and the server.

The code lives in a small owner-only file, hashed, so the process that shows
the QR code and the process that serves requests need not be the same. It is
single use, short lived and dies after a few wrong attempts.
"""

from __future__ import annotations

import hmac
import json
import secrets
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from jarvis.gateway.devices import hash_token
from jarvis.gateway.paths import write_private

CODE_TTL_SECONDS = 300.0
MAX_ATTEMPTS = 5
PAIRING_SCHEME = "jarvis"
PAIRING_VERSION = 1


class PairingCodes:
    def __init__(
        self,
        path: Path,
        clock: Callable[[], float] | None = None,
        ttl_seconds: float = CODE_TTL_SECONDS,
    ):
        self.path = path
        self._clock = clock if clock is not None else time.time
        self._ttl = float(ttl_seconds)

    def issue(self) -> str:
        """Create the current code, replacing any previous one."""
        code = secrets.token_urlsafe(16)
        self._write(hash_token(code), self._clock() + self._ttl, 0)
        return code

    def redeem(self, code: object) -> bool:
        """True once, for the right code, before it expires."""
        state = self._read()
        if state is None:
            return False
        digest, expires_at, attempts = state
        if self._clock() > expires_at or attempts >= MAX_ATTEMPTS:
            self.clear()
            return False
        if isinstance(code, str) and hmac.compare_digest(digest, hash_token(code)):
            self.clear()
            return True
        self._write(digest, expires_at, attempts + 1)
        return False

    def pending(self) -> bool:
        state = self._read()
        return state is not None and self._clock() <= state[1] and state[2] < MAX_ATTEMPTS

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)

    def _write(self, digest: str, expires_at: float, attempts: int) -> None:
        payload = {"code_sha256": digest, "expires_at": expires_at, "attempts": attempts}
        write_private(self.path, json.dumps(payload).encode("utf-8"))

    def _read(self) -> tuple[str, float, int] | None:
        try:
            raw = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(raw, dict):
            return None
        digest, expires_at, attempts = (
            raw.get("code_sha256"),
            raw.get("expires_at"),
            raw.get("attempts"),
        )
        if not isinstance(digest, str) or not isinstance(expires_at, int | float):
            return None
        if not isinstance(attempts, int) or isinstance(attempts, bool):
            return None
        return digest, float(expires_at), attempts


def pairing_uri(hosts: list[str], port: int, fingerprint: str, code: str, name: str) -> str:
    """What the QR code carries: where the Mac is, who it is, and the code.

    The certificate fingerprint lets the phone refuse any other server, on
    the home network as well as outside.
    """
    query = urlencode(
        {
            "v": PAIRING_VERSION,
            "hosts": ",".join(hosts),
            "port": port,
            "fp": fingerprint,
            "code": code,
            "name": name,
        },
        quote_via=quote,
    )
    return f"{PAIRING_SCHEME}://pair?{query}"


def parse_pairing_uri(uri: str) -> dict[str, object] | None:
    """Inverse of pairing_uri, used by tests and as the phone's reference."""
    parts = urlsplit(uri)
    if parts.scheme != PAIRING_SCHEME or parts.netloc != "pair":
        return None
    query = {key: values[-1] for key, values in parse_qs(parts.query).items()}
    try:
        if int(query["v"]) != PAIRING_VERSION:
            return None
        return {
            "hosts": [host for host in query["hosts"].split(",") if host],
            "port": int(query["port"]),
            "fingerprint": query["fp"],
            "code": query["code"],
            "name": query.get("name", ""),
        }
    except (KeyError, ValueError):
        return None
