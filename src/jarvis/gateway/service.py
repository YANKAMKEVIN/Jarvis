"""What a paired phone can do, independent of HTTP.

A written request becomes a planner mission; its progress and result are
published as events. A confirmation tapped on the phone counts as the user's
turn, exactly like a spoken yes: it is the authenticated owner answering.
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from jarvis.gateway.backend import Backend
from jarvis.gateway.events import EventLog
from jarvis.gateway.protocol import (
    CANCELLED,
    COMPLETED,
    FAILED,
    MAX_TEXT_LENGTH,
    NEEDS_CLARIFICATION,
    NEEDS_CONFIRMATION,
    RUNNING,
    ActionResult,
    Exchange,
    Outcome,
)

MAX_EXCHANGES = 50
PROGRESS_INTERVAL_SECONDS = 0.5
EXCHANGE_EVENT = "exchange"


class GatewayError(Exception):
    """A request the phone made cannot be honoured; code is part of the API."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def clean_text(text: object) -> str:
    if not isinstance(text, str) or not text.strip():
        raise GatewayError("empty_text", "Le message est vide.")
    cleaned = text.strip()
    if len(cleaned) > MAX_TEXT_LENGTH:
        raise GatewayError(
            "text_too_long", f"Message trop long ({MAX_TEXT_LENGTH} caracteres max)."
        )
    return cleaned


class GatewayService:
    def __init__(
        self,
        backend: Backend,
        events: EventLog | None = None,
        clock: Callable[[], float] | None = None,
        progress_interval: float = PROGRESS_INTERVAL_SECONDS,
    ):
        self.backend = backend
        self.events = events if events is not None else EventLog()
        self._clock = clock if clock is not None else time.time
        self._progress_interval = progress_interval
        self._exchanges: OrderedDict[str, Exchange] = OrderedDict()
        self._watchers: set[asyncio.Task[None]] = set()

    def exchanges(self) -> list[Exchange]:
        return list(self._exchanges.values())

    def exchange(self, exchange_id: str) -> Exchange:
        found = self._exchanges.get(exchange_id)
        if found is None:
            raise GatewayError("exchange_not_found", "Demande introuvable.", 404)
        return found

    def status(self) -> dict[str, Any]:
        return {
            "safe_mode": self.backend.safe_mode(),
            "running": sum(item.state == RUNNING for item in self._exchanges.values()),
            "last_seq": self.events.last_seq,
        }

    def send(self, device_id: str, text: object) -> Exchange:
        goal = clean_text(text)
        # The owner just wrote: anything prepared earlier may now be confirmed.
        self.backend.note_user_turn()
        started = self.backend.start_mission(goal)
        if not started.ok or started.mission_id is None:
            raise GatewayError(
                started.error_code or "mission_not_started",
                started.message or "Jarvis n'a pas pu lancer la demande.",
                409,
            )
        exchange = Exchange(
            id=started.mission_id, text=goal, created_at=self._clock(), device_id=device_id
        )
        self._exchanges[exchange.id] = exchange
        while len(self._exchanges) > MAX_EXCHANGES:
            self._exchanges.popitem(last=False)
        self._publish(exchange)
        watcher = asyncio.get_running_loop().create_task(self._watch(exchange))
        self._watchers.add(watcher)
        watcher.add_done_callback(self._watchers.discard)
        return exchange

    def answer(self, device_id: str, exchange_id: str, text: object) -> Exchange:
        """Answer a clarification: relaunch the request with the precision."""
        previous = self.exchange(exchange_id)
        if previous.state != NEEDS_CLARIFICATION:
            raise GatewayError("no_question_pending", "Aucune question en attente.", 409)
        precision = clean_text(text)
        suffix = f" (precision : {precision})"
        goal = previous.text[: max(0, MAX_TEXT_LENGTH - len(suffix))] + suffix
        exchange = self.send(device_id, goal[:MAX_TEXT_LENGTH])
        previous.state, previous.question = COMPLETED, None
        self._publish(previous)
        return exchange

    def cancel(self, exchange_id: str) -> Exchange:
        exchange = self.exchange(exchange_id)
        if exchange.state != RUNNING or not self.backend.cancel_mission(exchange.id):
            raise GatewayError("not_running", "Cette demande n'est plus en cours.", 409)
        return exchange

    async def decide(self, exchange_id: str, confirm: bool) -> Exchange:
        """Run or discard the outward action an exchange prepared."""
        exchange = self.exchange(exchange_id)
        pending = exchange.confirmation
        if exchange.state != NEEDS_CONFIRMATION or pending is None:
            raise GatewayError("no_pending_action", "Aucune action en attente.", 409)
        # Taken before awaiting: a double tap must not run the action twice.
        exchange.confirmation = None
        result: ActionResult
        if confirm:
            self.backend.note_user_turn()
            result = await self.backend.confirm(pending.token)
            exchange.state = COMPLETED if result.ok else FAILED
        else:
            result = await self.backend.cancel_pending(pending.token)
            exchange.state = CANCELLED
        exchange.reply = result.message or exchange.reply
        self._publish(exchange)
        return exchange

    async def aclose(self) -> None:
        for watcher in list(self._watchers):
            watcher.cancel()
        await asyncio.gather(*self._watchers, return_exceptions=True)
        self.events.close()

    def _publish(self, exchange: Exchange) -> None:
        exchange.seq = self.events.last_seq + 1
        self.events.publish(EXCHANGE_EVENT, exchange.to_wire())

    async def _watch(self, exchange: Exchange) -> None:
        waiter = asyncio.ensure_future(self.backend.wait_mission(exchange.id))
        try:
            while True:
                done, _ = await asyncio.wait({waiter}, timeout=self._progress_interval)
                if done:
                    break
                self._report_progress(exchange)
            outcome = waiter.result()
        except asyncio.CancelledError:
            waiter.cancel()
            raise
        except Exception:
            outcome = Outcome(FAILED, "Erreur interne de Jarvis.")
        self._finish(exchange, outcome)

    def _report_progress(self, exchange: Exchange) -> None:
        progress = self.backend.mission_progress(exchange.id)
        if progress is None:
            return
        changed = (progress.step_count, progress.current_step) != (
            exchange.step_count,
            exchange.current_step,
        )
        if changed:
            exchange.step_count = progress.step_count
            exchange.current_step = progress.current_step
            self._publish(exchange)

    def _finish(self, exchange: Exchange, outcome: Outcome) -> None:
        exchange.state = outcome.state
        exchange.reply = outcome.summary or None
        exchange.step_count = outcome.step_count
        exchange.current_step = None
        exchange.confirmation = outcome.confirmation
        exchange.question = outcome.question
        self._publish(exchange)
