"""Teacher realtime delivery manager for live classroom monitoring and alerts.

Maintains class-scoped WebSocket subscriptions with pre-handshake authorization,
broadcasting alerts, live telemetry updates, and intervention events to
authorized teachers.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class TeacherRealtimeManager:
    """Class-scoped WebSocket connection broker for Teacher Intelligence."""

    def __init__(self) -> None:
        self._active_connections: dict[uuid.UUID, set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, class_id: uuid.UUID, websocket: WebSocket) -> None:
        """Register an authorized WebSocket client under a specific class room."""
        async with self._lock:
            if class_id not in self._active_connections:
                self._active_connections[class_id] = set()
            self._active_connections[class_id].add(websocket)
        logger.info(
            "teacher_realtime_connected",
            extra={
                "class_id": str(class_id),
                "total_class_subscribers": len(self._active_connections[class_id]),
            },
        )

    async def disconnect(self, class_id: uuid.UUID, websocket: WebSocket) -> None:
        """Unregister a WebSocket client when disconnecting."""
        async with self._lock:
            if class_id in self._active_connections:
                self._active_connections[class_id].discard(websocket)
                if not self._active_connections[class_id]:
                    del self._active_connections[class_id]
        logger.info(
            "teacher_realtime_disconnected",
            extra={"class_id": str(class_id)},
        )

    async def broadcast_to_class(
        self,
        class_id: uuid.UUID,
        message: dict[str, Any],
    ) -> None:
        """Broadcast an event payload to active teacher connections for the class."""
        async with self._lock:
            sockets = list(self._active_connections.get(class_id, set()))

        if not sockets:
            return

        dead_sockets: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(message)
            except Exception as exc:
                logger.warning(
                    "teacher_realtime_send_failed",
                    extra={"class_id": str(class_id), "error": str(exc)},
                )
                dead_sockets.append(ws)

        if dead_sockets:
            async with self._lock:
                if class_id in self._active_connections:
                    for dead in dead_sockets:
                        self._active_connections[class_id].discard(dead)
                    if not self._active_connections[class_id]:
                        del self._active_connections[class_id]

    def get_subscriber_count(self, class_id: uuid.UUID) -> int:
        """Return count of active teacher subscribers for this class."""
        return len(self._active_connections.get(class_id, set()))


# Global singleton instance for app-wide event distribution
teacher_realtime_manager = TeacherRealtimeManager()
