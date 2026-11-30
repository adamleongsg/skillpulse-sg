"""Thread-safe in-process Event Bus powering Real-Time Server-Sent Events (SSE)."""

from __future__ import annotations

import queue
import threading
import time
from datetime import datetime, timezone
from typing import Any


class EventBus:
    """Broadcasts platform domain events to connected SSE clients & keeps a rolling feed."""

    def __init__(self, max_history: int = 40) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[queue.Queue[dict[str, Any]]] = []
        self._history: list[dict[str, Any]] = []
        self._max_history = max_history
        self._seq = 0

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=64)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def publish(
        self,
        event_type: str,
        title: str,
        detail: str,
        category: str = "system",
        actor: str = "Platform",
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._seq += 1
            event = {
                "id": self._seq,
                "type": event_type,
                "category": category,
                "title": title,
                "detail": detail,
                "actor": actor,
                "meta": meta or {},
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "epoch_ms": int(time.time() * 1000),
            }
            self._history.append(event)
            if len(self._history) > self._max_history:
                self._history = self._history[-self._max_history :]
            subscribers = list(self._subscribers)

        for sub in subscribers:
            try:
                sub.put_nowait(event)
            except queue.Full:
                pass
        return event

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            return list(reversed(self._history[-limit:]))

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)
