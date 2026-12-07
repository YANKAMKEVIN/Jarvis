"""How MCP tools, results and errors are summarised for Jarvis (no I/O)."""

from __future__ import annotations

import asyncio
from typing import Any

from jarvis.mcp.config import MCPConfigError

MAX_DESCRIPTION_CHARS = 300


def _text_of(content) -> list[str]:
    texts = []
    for item in content or ():
        kind = getattr(item, "type", None)
        if kind == "text":
            texts.append(getattr(item, "text", ""))
        elif kind == "resource":
            text = getattr(getattr(item, "resource", None), "text", None)
            if text:
                texts.append(text)
    return texts


def _tool_summary(tool, auto_approved: bool) -> dict[str, Any]:
    schema = getattr(tool, "inputSchema", None) or {}
    properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
    annotations = getattr(tool, "annotations", None)
    return {
        "name": tool.name,
        "description": (getattr(tool, "description", None) or "")[:MAX_DESCRIPTION_CHARS],
        "arguments": {
            key: (value.get("type", "any") if isinstance(value, dict) else "any")
            for key, value in properties.items()
        },
        "required": list(schema.get("required", [])) if isinstance(schema, dict) else [],
        "read_only_hint": bool(getattr(annotations, "readOnlyHint", False)),
        "auto_approved": auto_approved,
    }


def _describe(error: BaseException) -> str:
    if isinstance(error, MCPConfigError):
        return str(error)
    if isinstance(error, FileNotFoundError):
        return "commande introuvable"
    if isinstance(error, (TimeoutError, asyncio.TimeoutError)):
        return "delai depasse"
    return type(error).__name__
