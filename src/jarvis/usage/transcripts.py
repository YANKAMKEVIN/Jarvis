"""Parse Claude Code transcript lines into usage rows, and price them (no I/O to the DB)."""

from __future__ import annotations

import json
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

# Only lines that contain this token carry a usage block; checking the raw bytes
# first lets us skip the ~75% of lines (user turns, tool results) cheaply.
_USAGE_MARKER = b'"usage"'


# Approximate Anthropic API list prices in USD per million tokens, by model
# family. Subscription (Claude Code) users do NOT pay these -- the figure is an
# "API-equivalent" estimate, surfaced as such. Keys are matched as substrings of
# the model id, most specific first.
_PRICES: tuple[tuple[str, dict[str, float]], ...] = (
    ("opus", {"input": 15.0, "output": 75.0, "cache_create": 18.75, "cache_read": 1.5}),
    ("sonnet", {"input": 3.0, "output": 15.0, "cache_create": 3.75, "cache_read": 0.3}),
    ("haiku", {"input": 0.8, "output": 4.0, "cache_create": 1.0, "cache_read": 0.08}),
    ("fable", {"input": 0.8, "output": 4.0, "cache_create": 1.0, "cache_read": 0.08}),
)


_DEFAULT_PRICE = {"input": 3.0, "output": 15.0, "cache_create": 3.75, "cache_read": 0.3}


_TOKEN_FIELDS = ("input", "output", "cache_create", "cache_read")


def model_family(model: str) -> str:
    low = (model or "").lower()
    for family, _ in _PRICES:
        if family in low:
            return family
    return "autre"


def estimate_cost(tokens: dict[str, float], model: str) -> float:
    """API-equivalent USD estimate for one bundle of token counts."""
    prices = _DEFAULT_PRICE
    low = (model or "").lower()
    for family, table in _PRICES:
        if family in low:
            prices = table
            break
    return sum(tokens.get(field, 0) * prices[field] / 1_000_000 for field in _TOKEN_FIELDS)


def decode_project(folder: str) -> str:
    """`-Users-kevinyankam-dev-Jarvis` -> `/Users/kevinyankam/dev/Jarvis`."""
    return folder.replace("-", "/") if folder.startswith("-") else folder


def _resolve_folder(folder: str, root: Path) -> tuple[Path, bool]:
    """Walk the real filesystem to undo Claude's lossy folder encoding, where
    '/', '.', ' ' and '-' all became '-'. Returns the deepest existing
    directory and whether the whole name resolved."""
    tokens = folder[1:].split("-")
    current, i = root, 0
    while i < len(tokens):
        for j in range(len(tokens), i, -1):
            parts = tokens[i:j]
            dot = parts[0] == "" and len(parts) > 1
            words = parts[1:] if dot else parts
            names = sorted({("." if dot else "") + sep.join(words) for sep in ("-", " ")})
            match = next((current / n for n in names if (current / n).is_dir()), None)
            if match is not None:
                current, i = match, j
                break
        else:
            return current, False
    return current, True


@lru_cache(maxsize=512)
def project_label(folder: str, root: str = "/", home: str | None = None) -> str:
    """`-Users-me-dev-kanto-2026` -> `kanto-2026`. Worktrees and sibling
    checkouts (`kanto-2026--claude-worktrees-x`, `kanto-2026-wt-s2a`) fold into
    their project, as long as the project folder still exists on disk."""
    decoded = decode_project(folder).rstrip("/")
    naive = decoded.rsplit("/", 1)[-1] or decoded or folder
    if not folder.startswith("-"):
        return naive
    base = Path(root)
    resolved, complete = _resolve_folder(folder, base)
    text = str(resolved)
    if "/.claude/worktrees" in text:
        resolved = Path(text.split("/.claude/worktrees", 1)[0])
        complete = True
    # A partial match that stops at the home folder or one of its direct
    # children ("dev", "Documents") says nothing about the project: the folder
    # was deleted, so keep the old last-segment guess.
    home_path = Path(home) if home is not None else base / Path.home().relative_to("/")
    if resolved == base or (not complete and len(resolved.parts) <= len(home_path.parts) + 1):
        return naive
    return resolved.name or naive


def _parse_ts(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        text = iso.replace("Z", "+00:00")
        return datetime.fromisoformat(text).timestamp()
    except (ValueError, TypeError):
        return None


def _as_int(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _parse_line(raw: bytes, folder: str) -> tuple | None:
    try:
        record = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None
    if record.get("type") != "assistant":
        return None
    message = record.get("message") or {}
    usage = message.get("usage")
    if not isinstance(usage, dict):
        return None
    model = message.get("model") or "?"
    if model == "<synthetic>":  # injected placeholder, no real API call
        return None
    uuid = record.get("uuid")
    ts = _parse_ts(record.get("timestamp"))
    if not uuid or ts is None:
        return None
    server = usage.get("server_tool_use") or {}
    day = time.strftime("%Y-%m-%d", time.localtime(ts))
    return (
        uuid,
        ts,
        day,
        model,
        project_label(folder),
        record.get("sessionId"),
        _as_int(usage.get("input_tokens")),
        _as_int(usage.get("output_tokens")),
        _as_int(usage.get("cache_creation_input_tokens")),
        _as_int(usage.get("cache_read_input_tokens")),
        _as_int((usage.get("output_tokens_details") or {}).get("thinking_tokens")),
        _as_int(server.get("web_search_requests")),
        _as_int(server.get("web_fetch_requests")),
    )
