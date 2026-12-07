"""Optional planner brain on the Claude API (JARVIS_PLANNER_BACKEND=claude)."""

from __future__ import annotations

import os
from typing import Any

from jarvis.planner.models import ModelTurn, PlannerModelError, ToolCall

DEFAULT_CLAUDE_PLANNER_MODEL = "claude-opus-5-5"
DEFAULT_CLAUDE_EFFORT = "medium"
CLAUDE_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicPlannerModel:
    """Optional planner brain on the Claude API (official `anthropic` SDK).

    Opt-in only (JARVIS_PLANNER_BACKEND=claude, extra `.[claude]`), to compare
    with the local default; ANTHROPIC_API_KEY or an `ant auth login` profile.
    Assistant turns are replayed with Claude's own content blocks (thinking
    included), as the API expects; refusals become a clear planner error.
    """

    def __init__(
        self,
        model: str | None = None,
        effort: str | None = None,
        client=None,
        max_tokens: int = 16000,
    ):
        self.name = model or os.environ.get(
            "JARVIS_CLAUDE_PLANNER_MODEL", DEFAULT_CLAUDE_PLANNER_MODEL
        )
        self.effort = effort or os.environ.get(
            "JARVIS_CLAUDE_PLANNER_EFFORT", DEFAULT_CLAUDE_EFFORT
        )
        self.max_tokens = max_tokens
        self._client = client
        self._raw_content: dict[str, Any] = {}

    def _get_client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as error:
                raise PlannerModelError(
                    "Le paquet anthropic n'est pas installe (pip install -e '.[claude]').",
                    "model_sdk_missing",
                ) from error
            self._client = anthropic.Anthropic()
        return self._client

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        request: dict[str, Any] = {
            "model": self.name,
            "max_tokens": self.max_tokens,
            "messages": self._to_claude(messages),
            "output_config": {"effort": self.effort},
            "betas": [CLAUDE_FALLBACK_BETA],
            "fallbacks": "default",
        }
        if system:
            request["system"] = system
        if tools:
            request["tools"] = [self._tool(schema) for schema in tools]
        try:
            response = self._get_client().beta.messages.create(**request)
        except PlannerModelError:
            raise
        except Exception as error:
            raise PlannerModelError(
                f"Erreur de l'API Claude ({type(error).__name__}).", "model_http_error"
            ) from error
        if getattr(response, "stop_reason", None) == "refusal":
            raise PlannerModelError(
                "Claude a refuse cette demande ; rien n'a ete execute.", "model_refusal"
            )
        text, calls = [], []
        for block in response.content:
            kind = getattr(block, "type", None)
            if kind == "text":
                text.append(block.text)
            elif kind == "tool_use":
                calls.append(
                    ToolCall(
                        id=block.id,
                        name=block.name,
                        arguments=block.input if isinstance(block.input, dict) else {},
                    )
                )
        if calls:
            self._raw_content[calls[0].id] = response.content
        return ModelTurn(text="\n".join(text).strip(), tool_calls=calls)

    @staticmethod
    def _tool(schema: dict) -> dict:
        function = schema.get("function", schema)
        return {
            "name": function["name"],
            "description": function.get("description", ""),
            "input_schema": function.get("parameters") or {"type": "object", "properties": {}},
        }

    def _to_claude(self, messages: list[dict]) -> list[dict]:
        out: list[dict] = []
        for message in messages:
            role = message["role"]
            if role == "system":
                continue
            if role == "tool":
                block = {
                    "type": "tool_result",
                    "tool_use_id": message.get("tool_call_id", ""),
                    "content": message["content"],
                }
                # All results of one assistant turn go back in a single user message.
                if (
                    out
                    and out[-1]["role"] == "user"
                    and isinstance(out[-1]["content"], list)
                    and all(b.get("type") == "tool_result" for b in out[-1]["content"])
                ):
                    out[-1]["content"].append(block)
                else:
                    out.append({"role": "user", "content": [block]})
            elif role == "assistant" and message.get("tool_calls"):
                raw = self._raw_content.get(message["tool_calls"][0].id)
                content = (
                    list(raw)
                    if raw is not None
                    else (
                        (
                            [{"type": "text", "text": message["content"]}]
                            if message.get("content")
                            else []
                        )
                        + [
                            {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments}
                            for c in message["tool_calls"]
                        ]
                    )
                )
                out.append({"role": "assistant", "content": content})
            else:
                out.append({"role": role, "content": message.get("content") or ""})
        return out
