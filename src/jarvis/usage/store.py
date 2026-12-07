"""Local, private index of Claude Code token usage (SQLite).

Jarvis reads the user's own Claude Code transcripts under ~/.claude/projects to
report how many tokens have been spent, by day, model and project -- entirely
offline, no API, no key. Only usage *metadata* is indexed: token counts, model
name, timestamp and the project folder name. Message content, prompts, tool
results and file paths are never read into the database.

Transcripts are append-only JSONL, one message per line. Ingestion is
incremental: each file is remembered by size and the byte offset parsed so far,
so re-indexing only reads newly appended lines. A cold first pass over a few GB
takes a handful of seconds; subsequent passes are near-instant.
"""

from __future__ import annotations

import os
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jarvis.storage_privacy import private_deletes
from jarvis.usage.schema import (
    _COLUMNS as _COLUMNS,
    _LABEL_VERSION as _LABEL_VERSION,
    _SCHEMA as _SCHEMA,
)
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


def default_usage_db_path() -> Path:
    override = os.environ.get("JARVIS_USAGE_DB_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / "Library" / "Application Support" / "Jarvis" / "usage.db"


def default_projects_dir() -> Path:
    override = os.environ.get("JARVIS_CLAUDE_PROJECTS_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".claude" / "projects"


@dataclass(frozen=True)
class IngestResult:
    files_scanned: int
    files_read: int
    new_events: int
    elapsed: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "files_scanned": self.files_scanned,
            "files_read": self.files_read,
            "new_events": self.new_events,
            "elapsed_seconds": round(self.elapsed, 2),
        }


class UsageStore:
    def __init__(
        self,
        db_path: str | Path | None = None,
        projects_dir: str | Path | None = None,
        clock: Callable[[], float] | None = None,
    ):
        self._db_path = Path(db_path).expanduser() if db_path is not None else None
        self._projects = Path(projects_dir).expanduser() if projects_dir is not None else None
        self._clock = clock if clock is not None else time.time
        self._initialized_path: Path | None = None

    @property
    def path(self) -> Path:
        return self._db_path if self._db_path is not None else default_usage_db_path()

    @property
    def projects_dir(self) -> Path:
        return self._projects if self._projects is not None else default_projects_dir()

    # --- ingestion ----------------------------------------------------------

    def ingest(self) -> IngestResult:
        start = time.time()
        conn = self._connect()
        files = sorted(self.projects_dir.glob("*/*.jsonl")) if self.projects_dir.exists() else []
        read = new = 0
        try:
            for path in files:
                added = self._ingest_file(conn, path)
                if added is not None:
                    read += 1
                    new += added
            conn.commit()
        finally:
            conn.close()
        return IngestResult(len(files), read, new, time.time() - start)

    def _ingest_file(self, conn: sqlite3.Connection, path: Path) -> int | None:
        try:
            stat = path.stat()
        except OSError:
            return None
        row = conn.execute(
            "SELECT size, offset FROM ingested WHERE path = ?", (str(path),)
        ).fetchone()
        offset = 0
        if row is not None:
            if row["size"] == stat.st_size:
                return None  # unchanged append-only log
            # Grew -> resume from offset; shrank/rotated -> reparse from start.
            offset = row["offset"] if stat.st_size > row["size"] else 0

        folder = path.parent.name
        batch: list[tuple] = []
        consumed = offset
        try:
            with path.open("rb") as handle:
                handle.seek(offset)
                for raw in handle:
                    if not raw.endswith(b"\n"):
                        break  # partial final line: leave it for next time
                    consumed += len(raw)
                    if _USAGE_MARKER in raw:
                        event = _parse_line(raw, folder)
                        if event is not None:
                            batch.append(event)
        except OSError:
            return None

        before = conn.total_changes
        if batch:
            conn.executemany(
                f"INSERT OR IGNORE INTO usage_events ({','.join(_COLUMNS)}) "
                f"VALUES ({','.join('?' for _ in _COLUMNS)})",
                batch,
            )
        added = conn.total_changes - before
        conn.execute(
            "INSERT OR REPLACE INTO ingested (path, size, mtime, offset) VALUES (?, ?, ?, ?)",
            (str(path), stat.st_size, stat.st_mtime, consumed),
        )
        return added

    # --- queries ------------------------------------------------------------

    def totals(self, since: float | None = None, until: float | None = None) -> dict[str, Any]:
        conn = self._connect()
        try:
            where, params = self._window(since, until)
            row = conn.execute(
                "SELECT COUNT(*) n, "
                "COALESCE(SUM(input),0) input, COALESCE(SUM(output),0) output, "
                "COALESCE(SUM(cache_create),0) cache_create, "
                "COALESCE(SUM(cache_read),0) cache_read, "
                "COALESCE(SUM(thinking),0) thinking, "
                "COALESCE(SUM(web_search),0) web_search, "
                "COALESCE(SUM(web_fetch),0) web_fetch, "
                "COUNT(DISTINCT day) days, COUNT(DISTINCT session) sessions "
                f"FROM usage_events{where}",
                params,
            ).fetchone()
            return self._summary(dict(row))
        finally:
            conn.close()

    def by_model(
        self, since: float | None = None, until: float | None = None
    ) -> list[dict[str, Any]]:
        return self._grouped("model", since, until)

    def by_project(
        self, since: float | None = None, until: float | None = None
    ) -> list[dict[str, Any]]:
        return self._grouped("project", since, until)

    def by_day(self, days: int = 30, until: float | None = None) -> list[dict[str, Any]]:
        end = until if until is not None else self._clock()
        start = end - days * 86400
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT day, "
                "SUM(input) input, SUM(output) output, "
                "SUM(cache_create) cache_create, SUM(cache_read) cache_read, "
                "SUM(thinking) thinking, COUNT(*) n "
                "FROM usage_events WHERE ts >= ? AND ts <= ? "
                "GROUP BY day ORDER BY day",
                (start, end),
            ).fetchall()
            return [self._row_summary(dict(r), key="day") for r in rows]
        finally:
            conn.close()

    def _grouped(
        self, column: str, since: float | None, until: float | None
    ) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            where, params = self._window(since, until)
            rows = conn.execute(
                f"SELECT {column} AS key, "
                "SUM(input) input, SUM(output) output, "
                "SUM(cache_create) cache_create, SUM(cache_read) cache_read, "
                "SUM(thinking) thinking, COUNT(*) n "
                f"FROM usage_events{where} GROUP BY {column} "
                "ORDER BY (SUM(input)+SUM(output)+SUM(cache_create)+SUM(cache_read)) DESC",
                params,
            ).fetchall()
            return [self._row_summary(dict(r), key="key", model_hint=column) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def _window(since: float | None, until: float | None) -> tuple[str, list[Any]]:
        clauses, params = [], []
        if since is not None:
            clauses.append("ts >= ?")
            params.append(since)
        if until is not None:
            clauses.append("ts <= ?")
            params.append(until)
        return (f" WHERE {' AND '.join(clauses)}" if clauses else "", params)

    def _summary(self, row: dict[str, Any]) -> dict[str, Any]:
        tokens = {f: int(row.get(f, 0) or 0) for f in _TOKEN_FIELDS}
        total = sum(tokens.values())
        return {
            "events": int(row.get("n", 0) or 0),
            "days": int(row.get("days", 0) or 0),
            "sessions": int(row.get("sessions", 0) or 0),
            "input": tokens["input"],
            "output": tokens["output"],
            "cache_create": tokens["cache_create"],
            "cache_read": tokens["cache_read"],
            "thinking": int(row.get("thinking", 0) or 0),
            "web_search": int(row.get("web_search", 0) or 0),
            "web_fetch": int(row.get("web_fetch", 0) or 0),
            "total_tokens": total,
        }

    def _row_summary(
        self, row: dict[str, Any], key: str, model_hint: str | None = None
    ) -> dict[str, Any]:
        tokens = {f: int(row.get(f, 0) or 0) for f in _TOKEN_FIELDS}
        total = sum(tokens.values())
        label = row.get(key)
        out = {
            key if key != "key" else (model_hint or "key"): label,
            "events": int(row.get("n", 0) or 0),
            "input": tokens["input"],
            "output": tokens["output"],
            "cache_create": tokens["cache_create"],
            "cache_read": tokens["cache_read"],
            "thinking": int(row.get("thinking", 0) or 0),
            "total_tokens": total,
        }
        if model_hint == "model":
            out["est_cost_usd"] = round(estimate_cost(tokens, str(label)), 4)
        return out

    def recent_sessions(self, limit: int = 10, since: float | None = None) -> list[dict[str, Any]]:
        """Most recent Claude Code sessions with per-session tokens and cost."""
        conn = self._connect()
        try:
            where, params = self._window(since, None)
            clause = (where + " AND session IS NOT NULL") if where else " WHERE session IS NOT NULL"
            rows = conn.execute(
                "SELECT session, model, project, "
                "SUM(input) input, SUM(output) output, "
                "SUM(cache_create) cache_create, SUM(cache_read) cache_read, "
                "COUNT(*) n, MIN(ts) first_ts, MAX(ts) last_ts "
                f"FROM usage_events{clause} GROUP BY session, model, project",
                params,
            ).fetchall()
        finally:
            conn.close()

        sessions: dict[str, dict[str, Any]] = {}
        for row in rows:
            data = sessions.setdefault(
                row["session"],
                {
                    "session": row["session"],
                    "events": 0,
                    "total_tokens": 0,
                    "est_cost_usd": 0.0,
                    "first_ts": row["first_ts"],
                    "last_ts": row["last_ts"],
                    "models": set(),
                    "projects": {},
                },
            )
            tokens = {f: int(row[f] or 0) for f in _TOKEN_FIELDS}
            data["events"] += int(row["n"] or 0)
            data["total_tokens"] += sum(tokens.values())
            data["est_cost_usd"] += estimate_cost(tokens, row["model"])
            data["models"].add(row["model"])
            data["first_ts"] = min(data["first_ts"], row["first_ts"])
            data["last_ts"] = max(data["last_ts"], row["last_ts"])
            data["projects"][row["project"]] = data["projects"].get(row["project"], 0) + int(
                row["n"] or 0
            )

        out = []
        for data in sessions.values():
            project = max(data["projects"], key=data["projects"].get) if data["projects"] else ""
            out.append(
                {
                    "session": data["session"],
                    "project": project,
                    "models": sorted(data["models"]),
                    "events": data["events"],
                    "total_tokens": data["total_tokens"],
                    "est_cost_usd": round(data["est_cost_usd"], 4),
                    "first_ts": data["first_ts"],
                    "last_ts": data["last_ts"],
                    "duration_min": round((data["last_ts"] - data["first_ts"]) / 60, 1),
                }
            )
        out.sort(key=lambda s: s["last_ts"], reverse=True)
        return out[: max(1, min(int(limit) if isinstance(limit, (int, float)) else 10, 50))]

    def clear(self) -> None:
        """Drop the whole index (both events and the ingestion cursor)."""
        conn = self._connect()
        try:
            conn.execute("DELETE FROM usage_events")
            conn.execute("DELETE FROM ingested")
            conn.commit()
        finally:
            conn.close()

    # --- connection ---------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        path = self.path
        initialized = self._initialized_path == path and path.exists()
        if not initialized:
            path.parent.mkdir(parents=True, exist_ok=True)
            os.chmod(path.parent, 0o700)
            if not path.exists():
                path.touch(mode=0o600)
            os.chmod(path, 0o600)
        conn = private_deletes(sqlite3.connect(path, timeout=5))
        conn.row_factory = sqlite3.Row
        if not initialized:
            conn.executescript(_SCHEMA)
            if conn.execute("PRAGMA user_version").fetchone()[0] < _LABEL_VERSION:
                # Project labels are computed at ingest; a better labeller
                # means re-reading the transcripts once.
                conn.execute("DELETE FROM usage_events")
                conn.execute("DELETE FROM ingested")
                conn.execute(f"PRAGMA user_version = {_LABEL_VERSION}")
                conn.commit()
            self._initialized_path = path
        return conn
