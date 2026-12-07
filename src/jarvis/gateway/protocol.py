"""Wire types of the gateway API (JSON, protocol version 1).

Pure data and mapping: no network, no Jarvis runtime. The phone app mirrors
these shapes; bump PROTOCOL_VERSION on any incompatible change.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PROTOCOL_VERSION = 1
MAX_TEXT_LENGTH = 500

# Exchange states. "running" covers queued and executing; the others are final
# until the user acts (confirmation, clarification).
RUNNING = "running"
COMPLETED = "completed"
NEEDS_CONFIRMATION = "needs_confirmation"
NEEDS_CLARIFICATION = "needs_clarification"
FAILED = "failed"
CANCELLED = "cancelled"
FINAL_STATES = frozenset({COMPLETED, FAILED, CANCELLED})
KNOWN_OUTCOMES = frozenset({COMPLETED, NEEDS_CONFIRMATION, NEEDS_CLARIFICATION, FAILED, CANCELLED})


@dataclass(frozen=True)
class Confirmation:
    """An outward action Jarvis prepared and will only run on the user's yes."""

    token: str
    tool: str
    app: str | None = None
    recipient: str | None = None
    text: str | None = None

    def to_wire(self) -> dict[str, Any]:
        return {
            "token": self.token,
            "tool": self.tool,
            "app": self.app,
            "recipient": self.recipient,
            "text": self.text,
        }


@dataclass(frozen=True)
class Outcome:
    """How a mission ended, reduced to what a phone needs to show."""

    state: str
    summary: str
    step_count: int = 0
    confirmation: Confirmation | None = None
    question: str | None = None


@dataclass(frozen=True)
class Progress:
    step_count: int
    current_step: str | None = None


@dataclass(frozen=True)
class StartResult:
    ok: bool
    mission_id: str | None = None
    error_code: str | None = None
    message: str = ""


@dataclass(frozen=True)
class ActionResult:
    ok: bool
    message: str
    error_code: str | None = None


@dataclass
class Exchange:
    """One written request and what became of it."""

    id: str
    text: str
    created_at: float
    device_id: str
    state: str = RUNNING
    reply: str | None = None
    step_count: int = 0
    current_step: str | None = None
    confirmation: Confirmation | None = None
    question: str | None = None
    # Number of the last event published for this exchange. An HTTP answer and
    # an event can reach the phone in either order: the higher seq is the newer.
    seq: int = 0

    def to_wire(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "seq": self.seq,
            "text": self.text,
            "created_at": self.created_at,
            "state": self.state,
            "reply": self.reply,
            "step_count": self.step_count,
            "current_step": self.current_step,
            "confirmation": self.confirmation.to_wire() if self.confirmation else None,
            "question": self.question,
        }


def _optional_text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def outcome_from_task(task: dict[str, Any]) -> Outcome:
    """Map a planner TaskOutcome.to_dict() to the wire outcome.

    Statuses the phone does not know (budget_exceeded, blocked, anything new)
    are reported as failed with the planner's own explanation.
    """
    status = task.get("status")
    summary = task.get("summary")
    pending = task.get("pending")
    pending = pending if isinstance(pending, dict) else {}
    count = task.get("step_count")
    state = status if status in KNOWN_OUTCOMES else FAILED
    confirmation: Confirmation | None = None
    question: str | None = None

    if state == NEEDS_CONFIRMATION:
        token = pending.get("token")
        if isinstance(token, str) and token:
            arguments = pending.get("arguments")
            arguments = arguments if isinstance(arguments, dict) else {}
            confirmation = Confirmation(
                token=token,
                tool=str(pending.get("tool") or ""),
                app=_optional_text(arguments.get("app_name"))
                or _optional_text(pending.get("target_app")),
                recipient=_optional_text(arguments.get("recipient")),
                text=_optional_text(arguments.get("text")),
            )
        else:
            state = FAILED
    elif state == NEEDS_CLARIFICATION:
        question = _optional_text(pending.get("question")) or _optional_text(summary)

    return Outcome(
        state=state,
        summary=summary if isinstance(summary, str) else "",
        step_count=count if isinstance(count, int) and not isinstance(count, bool) else 0,
        confirmation=confirmation,
        question=question,
    )
