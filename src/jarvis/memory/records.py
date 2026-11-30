"""Records of the long-term memory store: SQL schema, rows as dataclasses, errors."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from typing import Any


_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    subject TEXT NOT NULL,
    subject_key TEXT NOT NULL,
    content TEXT NOT NULL,
    source TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    last_used_at REAL,
    expires_at REAL,
    UNIQUE (kind, subject_key)
);

-- Activity journal: what Jarvis did, never the content it handled (no
-- message text, clipboard, typed text or file paths). Kept 30 days.
CREATE TABLE IF NOT EXISTS episodes (
    id INTEGER PRIMARY KEY,
    at REAL NOT NULL,
    tool TEXT NOT NULL,
    target TEXT,
    ok INTEGER NOT NULL,
    error_code TEXT
);

CREATE INDEX IF NOT EXISTS episodes_at ON episodes(at);

-- Mission history: the objective, final status and step count of finished
-- background missions. It survives a restart (the live task does not). Kept
-- 30 days. No step arguments, tool results or message content.
CREATE TABLE IF NOT EXISTS missions (
    id INTEGER PRIMARY KEY,
    at REAL NOT NULL,
    goal TEXT NOT NULL,
    status TEXT NOT NULL,
    step_count INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS missions_at ON missions(at);

CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    subject,
    content,
    content='memories',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memories_fts(rowid, subject, content)
    VALUES (new.id, new.subject, new.content);
END;

CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, subject, content)
    VALUES ('delete', old.id, old.subject, old.content);
END;

CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, subject, content)
    VALUES ('delete', old.id, old.subject, old.content);
    INSERT INTO memories_fts(rowid, subject, content)
    VALUES (new.id, new.subject, new.content);
END;
"""


class MemoryError(Exception):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class Memory:
    id: int
    kind: str
    subject: str
    content: str
    source: str
    created_at: float
    updated_at: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "subject": self.subject,
            "content": self.content,
            "source": self.source,
        }


@dataclass(frozen=True)
class Episode:
    id: int
    at: float
    tool: str
    target: str | None
    ok: bool
    error_code: str | None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(self.at)),
            "tool": self.tool,
            "ok": self.ok,
        }
        if self.target:
            payload["target"] = self.target
        if self.error_code:
            payload["error_code"] = self.error_code
        return payload


@dataclass(frozen=True)
class Mission:
    id: int
    at: float
    goal: str
    status: str
    step_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(self.at)),
            "goal": self.goal,
            "status": self.status,
            "step_count": self.step_count,
        }


class _ClosingConnection:
    """Context manager: commit on success, roll back on error, always close."""

    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def __enter__(self) -> sqlite3.Connection:
        return self._conn

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._conn.close()
