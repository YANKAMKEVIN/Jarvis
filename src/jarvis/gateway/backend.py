"""The seam between the gateway and Jarvis' runtime.

GatewayService only knows the Backend protocol, so the HTTP layer is tested
with a fake and the real adapter stays a thin, separately tested wrapper
around the live tool registry (missions, pending actions, safe mode).
"""

from __future__ import annotations

from typing import Any, Protocol

from jarvis.gateway.protocol import (
    FAILED,
    ActionResult,
    Outcome,
    Progress,
    StartResult,
    outcome_from_task,
)


class Backend(Protocol):
    def note_user_turn(self) -> None: ...

    def start_mission(self, goal: str) -> StartResult: ...

    async def wait_mission(self, mission_id: str) -> Outcome: ...

    def mission_progress(self, mission_id: str) -> Progress | None: ...

    def cancel_mission(self, mission_id: str) -> bool: ...

    async def confirm(self, token: str) -> ActionResult: ...

    async def cancel_pending(self, token: str) -> ActionResult: ...

    def safe_mode(self) -> bool: ...


def _action_result(result: object) -> ActionResult:
    if not isinstance(result, dict):
        return ActionResult(False, "Reponse inattendue de Jarvis.", "invalid_result")
    code = result.get("error_code")
    return ActionResult(
        ok=result.get("ok") is True,
        message=str(result.get("message") or ""),
        error_code=code if isinstance(code, str) else None,
    )


class RegistryBackend:
    """Backend over a jarvis.live ToolRegistry whose tools are already built."""

    def __init__(self, registry: Any, tools: dict[str, Any]):
        self._registry = registry
        self._tools = tools

    @classmethod
    def create(cls, registry: Any) -> RegistryBackend:
        # livekit_tools() also builds registry.tasks, the mission manager.
        tools = {tool.info.name: tool for tool in registry.livekit_tools()}
        return cls(registry, tools)

    def note_user_turn(self) -> None:
        self._registry.note_user_turn()

    def start_mission(self, goal: str) -> StartResult:
        result = self._registry.tasks.start(goal)
        identifier = result.get("task_id")
        if result.get("ok") is True and isinstance(identifier, str):
            return StartResult(True, mission_id=identifier)
        code = result.get("error_code")
        return StartResult(
            False,
            error_code=code if isinstance(code, str) else "mission_not_started",
            message=str(result.get("message") or ""),
        )

    async def wait_mission(self, mission_id: str) -> Outcome:
        mission = self._registry.tasks.missions.get(mission_id)
        if mission is None:
            return Outcome(FAILED, "Mission introuvable.")
        outcome = await mission.wait()
        if outcome is None:
            return Outcome(FAILED, "La mission s'est arretee sans resultat.")
        return outcome_from_task(outcome.to_dict())

    def mission_progress(self, mission_id: str) -> Progress | None:
        mission = self._registry.tasks.missions.get(mission_id)
        snapshot = mission.presentation() if mission is not None else None
        if snapshot is None:
            return None
        tool = snapshot.get("current_tool")
        return Progress(
            step_count=int(snapshot.get("step_count") or 0),
            current_step=tool if isinstance(tool, str) else None,
        )

    def cancel_mission(self, mission_id: str) -> bool:
        result = self._registry.tasks.cancel(mission_id)
        return result.get("ok") is True and result.get("cancel_requested") is True

    async def confirm(self, token: str) -> ActionResult:
        return _action_result(await self._tools["confirm_action"](token))

    async def cancel_pending(self, token: str) -> ActionResult:
        return _action_result(await self._tools["cancel_action"](token))

    def safe_mode(self) -> bool:
        return bool(getattr(self._registry, "read_only_mode", False))
