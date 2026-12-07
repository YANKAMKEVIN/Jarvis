"""Demonstration backend: a scripted Jarvis that touches nothing on the Mac.

`jarvis-gateway serve --demo` answers a phone without microphone, model or
permissions. It is what the mobile app is developed and contract-tested
against: every exchange state can be reached with an ordinary sentence.

    "préviens Paul que j'arrive"   -> an action to confirm
    "rappelle-moi d'appeler Paul"  -> a question to answer
    "plante"                       -> a failure
    "attends"                      -> runs until cancelled
    anything else                  -> completed
"""

from __future__ import annotations

import asyncio
import secrets
import unicodedata
from dataclasses import dataclass, field

from jarvis.gateway.protocol import (
    CANCELLED,
    COMPLETED,
    FAILED,
    NEEDS_CLARIFICATION,
    NEEDS_CONFIRMATION,
    ActionResult,
    Confirmation,
    Outcome,
    Progress,
    StartResult,
)

STEP_SECONDS = 0.4
DEMO_STEPS = ("recall", "open_app", "find_ui_elements")


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


@dataclass
class _Mission:
    goal: str
    task: asyncio.Task[Outcome] | None = None
    step_count: int = 0
    current_step: str | None = None
    cancelled: asyncio.Event = field(default_factory=asyncio.Event)


class DemoBackend:
    def __init__(self, step_seconds: float = STEP_SECONDS):
        self._step_seconds = step_seconds
        self._missions: dict[str, _Mission] = {}
        # token -> user turn count when the action was prepared
        self._pending: dict[str, int] = {}
        self._user_turns = 0

    def note_user_turn(self) -> None:
        self._user_turns += 1

    def start_mission(self, goal: str) -> StartResult:
        mission_id = secrets.token_hex(8)
        mission = _Mission(goal)
        mission.task = asyncio.get_running_loop().create_task(self._run(mission))
        self._missions[mission_id] = mission
        return StartResult(True, mission_id=mission_id)

    async def wait_mission(self, mission_id: str) -> Outcome:
        mission = self._missions.get(mission_id)
        if mission is None or mission.task is None:
            return Outcome(FAILED, "Mission introuvable.")
        return await asyncio.shield(mission.task)

    def mission_progress(self, mission_id: str) -> Progress | None:
        mission = self._missions.get(mission_id)
        if mission is None:
            return None
        return Progress(mission.step_count, mission.current_step)

    def cancel_mission(self, mission_id: str) -> bool:
        mission = self._missions.get(mission_id)
        if mission is None or mission.task is None or mission.task.done():
            return False
        mission.cancelled.set()
        return True

    async def confirm(self, token: str) -> ActionResult:
        prepared_at = self._pending.get(token)
        if prepared_at is None:
            return ActionResult(
                False, "Aucune action en attente de confirmation.", "no_pending_action"
            )
        # Same rule as the real Jarvis: the owner must have acted since the preparation.
        if self._user_turns <= prepared_at:
            return ActionResult(
                False,
                "L'utilisateur n'a rien dit depuis la preparation.",
                "confirmation_needs_user_turn",
            )
        del self._pending[token]
        return ActionResult(True, "Message envoyé (démonstration : rien n'est parti).")

    async def cancel_pending(self, token: str) -> ActionResult:
        self._pending.pop(token, None)
        return ActionResult(True, "Action annulée, rien n'a été envoyé.")

    def safe_mode(self) -> bool:
        return False

    async def _run(self, mission: _Mission) -> Outcome:
        words = _plain(mission.goal)
        steps = DEMO_STEPS if "attends" not in words else DEMO_STEPS * 1000
        for step in steps:
            mission.current_step = step
            try:
                await asyncio.wait_for(mission.cancelled.wait(), self._step_seconds)
            except TimeoutError:
                mission.step_count += 1
                continue
            mission.current_step = None
            return Outcome(CANCELLED, "Demande annulée.", mission.step_count)
        mission.current_step = None
        return self._outcome(mission.goal, words, mission.step_count)

    def _outcome(self, goal: str, words: str, steps: int) -> Outcome:
        if "plante" in words:
            return Outcome(FAILED, "Je n'ai pas réussi (échec de démonstration).", steps)
        if "rappelle" in words:
            question = "À quelle heure dois-je te le rappeler ?"
            return Outcome(NEEDS_CLARIFICATION, question, steps, question=question)
        if "previens" in words or "envoie" in words:
            token = secrets.token_hex(8)
            self._pending[token] = self._user_turns
            action = Confirmation(
                token, "prepare_send_message", "WhatsApp", "Paul", "J'arrive bientôt."
            )
            return Outcome(
                NEEDS_CONFIRMATION, "J'ai préparé le message.", steps, confirmation=action
            )
        return Outcome(COMPLETED, f"C'est fait : {goal}", steps)
