"""Numbered, bounded event journal the phone follows over a WebSocket.

A phone loses its connection all the time. Each event carries a sequence
number, so on reconnect the phone asks for what it missed instead of
guessing. The journal lives in memory only.
"""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass
from typing import Any

DEFAULT_CAPACITY = 200
SUBSCRIBER_QUEUE_SIZE = 64


@dataclass(frozen=True)
class Event:
    seq: int
    type: str
    payload: dict[str, Any]

    def to_wire(self) -> dict[str, Any]:
        return {"seq": self.seq, "type": self.type, "payload": self.payload}


class EventLog:
    def __init__(self, capacity: int = DEFAULT_CAPACITY):
        self._events: deque[Event] = deque(maxlen=max(1, capacity))
        self._seq = 0
        self._subscribers: set[asyncio.Queue[Event | None]] = set()

    @property
    def last_seq(self) -> int:
        return self._seq

    def publish(self, event_type: str, payload: dict[str, Any]) -> Event:
        self._seq += 1
        event = Event(self._seq, event_type, payload)
        self._events.append(event)
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                # A stalled phone is dropped; it reconnects and resyncs.
                self._subscribers.discard(queue)
                _force_close(queue)
        return event

    def since(self, seq: int) -> list[Event]:
        return [event for event in self._events if event.seq > seq]

    def truncated_before(self, seq: int) -> bool:
        """True when events after seq were already evicted: resync needed."""
        oldest = self._events[0].seq if self._events else self._seq + 1
        return seq + 1 < oldest

    def subscribe(self) -> asyncio.Queue[Event | None]:
        queue: asyncio.Queue[Event | None] = asyncio.Queue(SUBSCRIBER_QUEUE_SIZE)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Event | None]) -> None:
        self._subscribers.discard(queue)

    def close(self) -> None:
        for queue in list(self._subscribers):
            _force_close(queue)
        self._subscribers.clear()


def _force_close(queue: asyncio.Queue[Event | None]) -> None:
    """Wake the reader with the end marker, making room for it if needed."""
    while True:
        try:
            queue.put_nowait(None)
            return
        except asyncio.QueueFull:
            queue.get_nowait()
