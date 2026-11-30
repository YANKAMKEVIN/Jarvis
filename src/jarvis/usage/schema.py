"""SQLite schema of the usage index; bump _LABEL_VERSION when labels must be recomputed."""

from __future__ import annotations

from jarvis.usage.transcripts import (
    _DEFAULT_PRICE as _DEFAULT_PRICE,
    _PRICES as _PRICES,
    _TOKEN_FIELDS as _TOKEN_FIELDS,
    _USAGE_MARKER as _USAGE_MARKER,
    _as_int as _as_int,
    _parse_line as _parse_line,
    _parse_ts as _parse_ts,
    _resolve_folder as _resolve_folder,
    decode_project as decode_project,
    estimate_cost as estimate_cost,
    model_family as model_family,
    project_label as project_label,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS usage_events (
    uuid TEXT PRIMARY KEY,
    ts REAL NOT NULL,
    day TEXT NOT NULL,
    model TEXT NOT NULL,
    project TEXT NOT NULL,
    session TEXT,
    input INTEGER NOT NULL,
    output INTEGER NOT NULL,
    cache_create INTEGER NOT NULL,
    cache_read INTEGER NOT NULL,
    thinking INTEGER NOT NULL,
    web_search INTEGER NOT NULL,
    web_fetch INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_day ON usage_events(day);
CREATE INDEX IF NOT EXISTS usage_ts ON usage_events(ts);
CREATE INDEX IF NOT EXISTS usage_model ON usage_events(model);

-- One row per transcript file, so re-ingestion only reads new bytes.
CREATE TABLE IF NOT EXISTS ingested (
    path TEXT PRIMARY KEY,
    size INTEGER NOT NULL,
    mtime REAL NOT NULL,
    offset INTEGER NOT NULL
);
"""


# Order matters for row -> tuple binding below.
_COLUMNS = (
    "uuid",
    "ts",
    "day",
    "model",
    "project",
    "session",
    "input",
    "output",
    "cache_create",
    "cache_read",
    "thinking",
    "web_search",
    "web_fetch",
)


# Bumped whenever project_label changes, so stored labels get recomputed.
_LABEL_VERSION = 1
