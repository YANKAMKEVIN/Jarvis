"""Background planner tasks for the voice session.

run_task must answer immediately (a realtime voice model cannot wait a
minute on a tool call), so bounded missions run as asyncio tasks. Each
mission can be polled or cancelled, and on completion an
announcement is handed to the voice layer, which speaks it.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict, deque

from jarvis.planner.engine import TaskOutcome
from jarvis.planner.resources import DesktopGate
from jarvis.planner.single_task import (
    MAX_GOAL_LENGTH as MAX_GOAL_LENGTH,
    RESEARCH_TOOLS as RESEARCH_TOOLS,
    OnFinished as OnFinished,
    _SingleTask as _SingleTask,
)

ACTIVE_STATES = {"queued", "waiting_dependency", "paused", "running", "cancelling"}


class TaskManager(_SingleTask):
    """Two running missions, up to six live requests, bounded session history.

    Default missions hold the shared desktop lease for their entire plan.
    Research missions are restricted by executable tool allowlist, not a prompt.
    """

    def __init__(self, engine_factory, on_finished=None, clock=None, desktop_gate=None):
        super().__init__(engine_factory, on_finished, clock)
        self.missions = OrderedDict()
        self.completed_order = deque(maxlen=10)
        self.desktop_gate = desktop_gate or DesktopGate()
        self.slots = asyncio.Semaphore(2)
        self.stopping = False

    @property
    def running(self):
        return any(
            mission.running and mission._outcome is None for mission in self.missions.values()
        )

    def start(self, goal, read_only=False, after_id=None):
        if after_id is not None and (
            not isinstance(after_id, str) or after_id not in self.missions
        ):
            return {
                "ok": False,
                "error_code": "dependency_not_found",
                "message": "La mission precedente est introuvable.",
            }
        if self.stopping:
            return {
                "ok": False,
                "error_code": "session_stopping",
                "message": "La session se ferme.",
            }
        if not isinstance(read_only, bool):
            return {
                "ok": False,
                "error_code": "invalid_mode",
                "message": "Mode de mission invalide.",
            }
        if sum(m.running for m in self.missions.values()) >= 6:
            return {
                "ok": False,
                "error_code": "task_queue_full",
                "message": "Six missions sont deja en cours ou en attente.",
            }

        async def finished(goal, outcome):
            self.completed_order.append(mission._id)
            if self.on_finished is not None:
                await self.on_finished(goal, outcome)

        mission = _SingleTask(self.engine_factory, finished, self.clock)
        mission.read_only = read_only
        mission.dependency = self.missions.get(after_id)
        mission.desktop_gate, mission.slots = self.desktop_gate, self.slots
        result = mission.start(goal)
        if not result.get("ok"):
            return result
        self.missions[mission._id] = mission
        self._task = mission._task  # compatibility for integrations awaiting the latest launch
        while len(self.missions) > 10:
            oldest = next((key for key, item in self.missions.items() if not item.running), None)
            if oldest is None:
                break
            del self.missions[oldest]
        return {**result, "after_id": after_id}

    def _primary(self):
        return next(
            (m for m in self.missions.values() if m.running and m._outcome is None),
            next(reversed(self.missions.values()), None),
        )

    def status(self, task_id=None):
        if task_id is not None:
            mission = self.missions.get(task_id)
            if mission is None:
                return {
                    "ok": False,
                    "error_code": "task_not_found",
                    "message": "Mission introuvable dans cette session.",
                }
            return {**mission.status(), "task_id": task_id, "state": mission.progress()["status"]}
        if len(self.missions) > 1:
            return {
                "ok": True,
                "running": self.running,
                "tasks": [self.status(key) for key in self.missions],
            }
        primary = self._primary()
        return self.status(primary._id) if primary else super().status()

    def cancel(self, task_id=None):
        if task_id is not None:
            mission = self.missions.get(task_id)
            if mission is None:
                return {
                    "ok": False,
                    "error_code": "task_not_found",
                    "message": "Mission introuvable dans cette session.",
                }
            return {**mission.cancel(), "task_id": task_id}
        active = [m for m in self.missions.values() if m.running and m._outcome is None]
        if len(active) > 1:
            return {
                "ok": False,
                "error_code": "ambiguous_task",
                "message": "Plusieurs missions sont actives. Demande laquelle annuler puis utilise son task_id.",
                "tasks": [{"task_id": m._id, "goal": m._goal} for m in active],
            }
        return (
            active[0].cancel()
            if active
            else {
                "ok": True,
                "cancel_requested": False,
                "message": "Aucune tache en cours a annuler.",
            }
        )

    def pause(self, task_id):
        mission = self.missions.get(task_id)
        if mission is None:
            return {"ok": False, "error_code": "task_not_found", "message": "Mission introuvable."}
        if (
            mission._outcome is not None
            or mission.phase not in {"queued", "waiting_dependency", "paused"}
            or mission._cancel.is_set()
        ):
            return {
                "ok": False,
                "error_code": "task_not_pauseable",
                "message": "Seule une mission en attente peut etre mise en pause. Une action lancee n’est pas interrompue.",
            }
        mission.resume_event.clear()
        mission.phase = "paused"
        return {"ok": True, "task_id": task_id, "state": "paused"}

    def resume(self, task_id):
        mission = self.missions.get(task_id)
        if mission is None:
            return {"ok": False, "error_code": "task_not_found", "message": "Mission introuvable."}
        if (
            mission._outcome is not None
            or mission._cancel.is_set()
            or mission.resume_event.is_set()
        ):
            return {
                "ok": False,
                "error_code": "task_not_paused",
                "message": "Cette mission n’est pas en pause.",
            }
        mission.resume_event.set()
        mission.phase = "queued"
        return {"ok": True, "task_id": task_id, "state": "queued"}

    def cancel_all(self):
        self.stopping = True
        for mission in self.missions.values():
            mission.cancel()

    def progress(self):
        primary = self._primary()
        return primary.progress() if primary else None

    def presentation(self):
        primary = self._primary()
        return primary.presentation() if primary else None

    def presentations(self):
        return [mission.presentation() for mission in self.missions.values()]

    async def wait(self):
        missions = list(self.missions.values())
        if missions:
            await asyncio.gather(*(m.wait() for m in missions))
            return missions[-1]._outcome
        return None

    def last_completed(self):
        for identifier in reversed(self.completed_order):
            mission = self.missions.get(identifier)
            if mission is None:
                continue
            result = mission.last_completed()
            if result is not None:
                return result
        return super().last_completed()


def announcement_for(goal: str, outcome: TaskOutcome) -> str:
    """Instructions for the voice model to speak a finished task's result."""
    if outcome.status == "needs_confirmation" and outcome.pending:
        arguments = outcome.pending.get("arguments") or {}
        token = outcome.pending.get("token")
        app = arguments.get("app_name") or outcome.pending.get("target_app") or "l'application"
        recipient = arguments.get("recipient") or "la conversation ouverte"
        text = arguments.get("text") or ""
        return (
            "La tache en arriere-plan a PREPARE un message, rien n'est encore envoye. "
            f"Application : {app}. Destinataire : {recipient}. Message : « {text} ». "
            "Annonce ces trois elements a l'utilisateur et demande une confirmation "
            f'explicite. Seulement sur un oui clair, appelle confirm_action(token="{token}") ; '
            f'sinon appelle cancel_action(token="{token}").'
        )
    if outcome.status == "needs_clarification":
        question = (outcome.pending or {}).get("question") or outcome.summary
        return (
            "La tache en arriere-plan a besoin d'une precision pour continuer. "
            f"Pose cette question a l'utilisateur, simplement : « {question} » "
            "Quand il repond, relance la tache avec cette information (run_task)."
        )
    if outcome.status == "completed":
        return (
            f"La tache « {goal} » est terminee. Resultat du planificateur : {outcome.summary} "
            "Annonce ce resultat a l'utilisateur en une ou deux phrases, sans detailler les "
            "etapes, et sans affirmer ce que le resultat ne confirme pas."
        )
    if outcome.status == "cancelled":
        return "La tache en arriere-plan a ete annulee. Confirme-le brievement."
    return (
        f"La tache « {goal} » n'a pas abouti. Raison : {outcome.summary} "
        "Dis-le brievement a l'utilisateur et propose de reessayer ou de le faire "
        "autrement, sans inventer de resultat."
    )
