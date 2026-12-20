"""Teacher realtime delivery manager for live classroom monitoring and alerts.

Maintains class-scoped WebSocket subscriptions with pre-handshake authorization,
broadcasting alerts, live telemetry updates, and intervention events to
authorized teachers locally and across workers via Redis Pub/Sub.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from fastapi import WebSocket

from backend.app.infrastructure.redis_pubsub import PubSubBroker, redis_pubsub_broker

logger = logging.getLogger(__name__)

_TEACHER_CHANNEL_PREFIX = "rt:teacher:class:"
_TEACHER_CHANNEL_PATTERN = "rt:teacher:class:*"


def _teacher_channel(class_id: uuid.UUID) -> str:
    return f"{_TEACHER_CHANNEL_PREFIX}{class_id}"


class TeacherRealtimeManager:
    """Class-scoped WebSocket connection broker for Teacher Intelligence."""

    def __init__(self, *, broker: PubSubBroker | None = None) -> None:
        self._active_connections: dict[uuid.UUID, set[WebSocket]] = {}
        self._lock = asyncio.Lock()
        self._broker: PubSubBroker = broker or redis_pubsub_broker
        self._broker.register_pattern_handler(
            _TEACHER_CHANNEL_PATTERN, self._handle_remote_event
        )

    async def _handle_remote_event(self, channel: str, payload: dict[str, Any]) -> None:
        """Deliver class broadcast published by another worker locally."""
        if not channel.startswith(_TEACHER_CHANNEL_PREFIX):
            return
        raw_cid = channel[len(_TEACHER_CHANNEL_PREFIX) :]
        try:
            class_id = uuid.UUID(raw_cid)
        except ValueError:
            return
        message = payload.get("message")
        if isinstance(message, dict):
            await self._broadcast_local(class_id, message)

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

    async def _broadcast_local(
        self,
        class_id: uuid.UUID,
        message: dict[str, Any],
    ) -> None:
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

    async def broadcast_to_class(
        self,
        class_id: uuid.UUID,
        message: dict[str, Any],
    ) -> None:
        """Broadcast an event payload locally and to peer workers via Redis Pub/Sub."""
        await self._broadcast_local(class_id, message)
        await self._broker.publish(
            _teacher_channel(class_id),
            {"message": message},
        )

    def get_subscriber_count(self, class_id: uuid.UUID) -> int:
        """Return count of local active teacher subscribers for this class."""
        return len(self._active_connections.get(class_id, set()))


# Global singleton instance for app-wide event distribution
teacher_realtime_manager = TeacherRealtimeManager()
