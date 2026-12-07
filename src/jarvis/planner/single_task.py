"""One planner mission: start, status, cancellation and the bounded run loop (base of TaskManager)."""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any

from jarvis.planner.engine import PlannerEngine, StepRecord, TaskOutcome
from jarvis.planner.resources import WaitingCancelled, acquire

MAX_GOAL_LENGTH = 500


OnFinished = Callable[[str, TaskOutcome], Awaitable[None]]


class _SingleTask:
    def __init__(
        self,
        engine_factory: Callable[[], PlannerEngine],
        on_finished: OnFinished | None = None,
        clock: Callable[[], float] | None = None,
    ):
        self.engine_factory = engine_factory
        self.on_finished = on_finished
        self.clock = clock if clock is not None else time.monotonic
        self._task: asyncio.Task | None = None
        self._cancel = threading.Event()
        self._goal: str | None = None
        self._steps: list[StepRecord] = []
        self._started = 0.0
        self._outcome: TaskOutcome | None = None
        self._id: str | None = None
        self._current_tool = None
        self._run_started: float | None = None
        self._budget: tuple[int, float] | None = None
        self.phase = "queued"
        self.read_only = False
        self.desktop_gate = None
        self.slots = None
        self.dependency = None
        self.resume_event = asyncio.Event()
        self.resume_event.set()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self, goal: str) -> dict[str, Any]:
        if not isinstance(goal, str) or not goal.strip():
            return {
                "ok": False,
                "error_code": "invalid_goal",
                "message": "L'objectif de la tache est vide.",
            }
        if len(goal) > MAX_GOAL_LENGTH:
            return {
                "ok": False,
                "error_code": "goal_too_long",
                "message": f"Objectif trop long ({MAX_GOAL_LENGTH} caracteres max).",
            }
        if self.running:
            return {
                "ok": False,
                "error_code": "task_already_running",
                "message": "Une tache est deja en cours. Attends sa fin ou annule-la.",
            }

        self._goal = goal.strip()
        self._id = uuid.uuid4().hex
        self._cancel = threading.Event()
        self._steps = []
        self._current_tool = None
        self._outcome = None
        self._run_started = None
        self._budget = None
        self._started = self.clock()
        self._task = asyncio.get_running_loop().create_task(self._run(self._goal, self._cancel))
        return {
            "ok": True,
            "task_started": True,
            "task_id": self._id,
            "message": (
                "Tache lancee en arriere-plan. Dis simplement a l'utilisateur que "
                "tu t'en occupes ; le resultat sera annonce a la fin."
            ),
        }

    def status(self) -> dict[str, Any]:
        if self.running and self._outcome is None:
            last = self._steps[-1].tool if self._steps else None
            return {
                "ok": True,
                "running": True,
                "goal": self._goal,
                "step_count": len(self._steps),
                "last_tool": last,
                "elapsed_seconds": int(self.clock() - self._started),
                "message": "Une tache est en cours.",
            }
        if self._outcome is not None:
            return {
                "ok": True,
                "running": False,
                "goal": self._goal,
                "last_task": self._outcome.to_dict(),
                "message": "Aucune tache en cours ; voici la derniere.",
            }
        return {"ok": True, "running": False, "message": "Aucune tache lancee."}

    def cancel(self) -> dict[str, Any]:
        if not self.running:
            return {
                "ok": True,
                "cancel_requested": False,
                "message": "Aucune tache en cours a annuler.",
            }
        self._cancel.set()
        return {
            "ok": True,
            "cancel_requested": True,
            "message": "Annulation demandee : la tache s'arrete avant l'etape suivante.",
        }

    def progress(self) -> dict[str, Any] | None:
        """Presentation snapshot: no goal, arguments, result text or approval token."""
        if self._id is None:
            return None
        status = (
            self._outcome.status
            if self._outcome is not None
            else (
                ("cancelling" if self._cancel.is_set() else self.phase)
                if self.running
                else "unknown"
            )
        )
        snapshot = {
            "id": self._id,
            "status": status,
            "steps": [step.to_dict() for step in self._steps],
            "step_count": len(self._steps),
        }
        if self.running and self._run_started is not None and self._budget is not None:
            # Budget of the planner run (steps and seconds), shown beside the timeline.
            snapshot.update(
                elapsed_seconds=int(self.clock() - self._run_started),
                max_steps=self._budget[0],
                max_seconds=int(self._budget[1]),
            )
        return snapshot

    def last_completed(self) -> tuple[str, list[str]] | None:
        """The last successfully completed task as (goal, ordered ok tool names).

        Used to learn a reusable procedure from a task that just worked. Only
        tool names are exposed — never arguments or content.
        """
        if (
            self._outcome is not None
            and self._outcome.status == "completed"
            and isinstance(self._goal, str)
            and self._goal.strip()
        ):
            tools = [step.tool for step in self._outcome.steps if step.ok]
            if tools:
                return self._goal, tools
        return None

    def presentation(self) -> dict[str, Any] | None:
        """Desktop-only mission objective; no tool arguments or model summary.

        Unlike progress(), this deliberately exposes the task objective for
        the local session card. Never journal or persist this snapshot.
        """
        snapshot = self.progress()
        if snapshot is not None:
            snapshot.update(
                objective=self._goal,
                current_tool=self._current_tool,
                read_only=self.read_only,
                after_id=self.dependency._id if self.dependency else None,
            )
        return snapshot

    def _action_changed(self, name):
        self._current_tool = name

    async def wait(self) -> TaskOutcome | None:
        """Await the current task (tests and shutdown)."""
        if self._task is not None:
            await asyncio.shield(self._task)
        return self._outcome

    @asynccontextmanager
    async def resources(self, cancel):
        if self.desktop_gate is None:
            yield
            return
        if self.read_only:
            async with acquire(self.slots, cancel):
                yield
        else:
            async with self.desktop_gate.hold(cancel):
                async with acquire(self.slots, cancel):
                    yield

    async def _ready(self, cancel):
        while True:
            if cancel.is_set():
                raise WaitingCancelled()
            if not self.resume_event.is_set():
                self.phase = "paused"
            elif self.dependency is not None and self.dependency._outcome is None:
                self.phase = "waiting_dependency"
            else:
                if self.dependency is not None and self.dependency._outcome.status != "completed":
                    return False
                self.phase = "queued"
                return True
            await asyncio.sleep(0.05)

    async def _run(self, goal: str, cancel: threading.Event) -> None:
        try:
            while True:
                if not await self._ready(cancel):
                    outcome = TaskOutcome(
                        "blocked",
                        "La mission precedente n’est pas terminee avec le statut completed. Aucune action lancee.",
                    )
                    break
                stop = SimpleNamespace(
                    is_set=lambda: cancel.is_set() or not self.resume_event.is_set()
                )
                try:
                    async with self.resources(stop):
                        # A pause requested while waiting must release all resources.
                        if not self.resume_event.is_set():
                            continue
                        if cancel.is_set():
                            raise WaitingCancelled()
                        self.phase = "running"
                        engine = self.engine_factory()
                        self._run_started = self.clock()
                        if isinstance(engine, PlannerEngine):
                            self._budget = (engine.max_steps, engine.max_seconds)
                        if self.read_only:
                            if not isinstance(engine, PlannerEngine):
                                raise ValueError("Research requires a restricted planner")
                            engine.tools = {
                                name: tool
                                for name, tool in engine.tools.items()
                                if name in RESEARCH_TOOLS
                            }
                            engine.schemas = [
                                schema
                                for schema in engine.schemas
                                if schema["function"]["name"]
                                in RESEARCH_TOOLS | {"ask_clarification"}
                            ]
                        if isinstance(engine, PlannerEngine):
                            engine.on_action = self._action_changed
                        outcome = await engine.run(goal, cancel, on_step=self._steps.append)
                        break
                except WaitingCancelled:
                    if cancel.is_set():
                        raise
                    # A queued pause withdraws from resource waiters immediately.
                    continue

        except WaitingCancelled:
            outcome = TaskOutcome(
                "cancelled",
                "Mission annulee avant son execution ou l’etape suivante.",
                list(self._steps),
            )
        except Exception as error:
            outcome = TaskOutcome(
                "failed", f"Erreur interne de la tache : {error}", list(self._steps)
            )
        self._outcome = outcome
        self._current_tool = None
        if self.on_finished is not None:
            try:
                await self.on_finished(goal, outcome)
            except Exception:
                pass


# Strict subset of the planner allowlist. No browser, clipboard, capture,
# filesystem mutation, UI inspection, keyboard, mouse or message preparation.
RESEARCH_TOOLS = frozenset(
    {
        "web_answer",
        "recall",
        "recent_activity",
        "list_files",
        "find_files",
        "get_file_info",
        "get_volume",
        "is_app_running",
        "get_media_state",
        "search_notes",
        "read_note",
        "compare_documents",
        "extract_document_actions",
        "find_free_slots",
        "calendar_conflicts",
    }
)
