"""Dedicated WebRTC signaling & room presence WebSocket manager for Online Classrooms.

Completely separate from `/api/v1/monitoring/ws/*` and `/api/v1/teacher/ws/*`:
handles room-scoped participant notifications, targeted SDP offer/answer/ICE relay,
in-room chat broadcasts, and session termination events.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ClassroomRealtimeManager:
    """Session-scoped WebSocket broker for online classroom signaling and chat."""

    def __init__(self) -> None:
        # session_id -> { user_id -> set[WebSocket] }
        self._rooms: dict[uuid.UUID, dict[uuid.UUID, set[WebSocket]]] = {}
        self._lock = asyncio.Lock()

    async def connect(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        websocket: WebSocket,
    ) -> list[uuid.UUID]:
        """Register an authorized client socket and return current peer IDs."""
        async with self._lock:
            peers = self._rooms.setdefault(session_id, {})
            existing_user_ids = [uid for uid in peers if uid != user_id]
            peers.setdefault(user_id, set()).add(websocket)
        logger.info(
            "classroom_ws_connected",
            extra={
                "session_id": str(session_id),
                "user_id": str(user_id),
                "peer_count": len(existing_user_ids),
            },
        )
        return existing_user_ids

    async def disconnect(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        websocket: WebSocket,
    ) -> bool:
        """Unregister client socket. Returns True if user has no remaining sockets."""
        became_empty = False
        async with self._lock:
            peers = self._rooms.get(session_id)
            if peers and user_id in peers:
                peers[user_id].discard(websocket)
                if not peers[user_id]:
                    del peers[user_id]
                    became_empty = True
                if not peers:
                    del self._rooms[session_id]
        logger.info(
            "classroom_ws_disconnected",
            extra={
                "session_id": str(session_id),
                "user_id": str(user_id),
                "user_fully_disconnected": became_empty,
            },
        )
        return became_empty

    async def broadcast_to_room(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
        *,
        exclude_user_id: uuid.UUID | None = None,
    ) -> None:
        """Broadcast an event payload to all connected participants in session_id."""
        async with self._lock:
            peers = self._rooms.get(session_id, {})
            targets: list[tuple[uuid.UUID, WebSocket]] = [
                (uid, ws)
                for uid, sockets in peers.items()
                if exclude_user_id is None or uid != exclude_user_id
                for ws in sockets
            ]

        if not targets:
            return

        dead: list[tuple[uuid.UUID, WebSocket]] = []
        for uid, ws in targets:
            try:
                await ws.send_json(payload)
            except Exception as exc:
                logger.warning(
                    "classroom_ws_send_failed",
                    extra={
                        "session_id": str(session_id),
                        "target_user_id": str(uid),
                        "error": str(exc),
                    },
                )
                dead.append((uid, ws))

        if dead:
            for uid, ws in dead:
                await self.disconnect(session_id, uid, ws)

    async def send_to_user(
        self,
        session_id: uuid.UUID,
        target_user_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> bool:
        """Relay a targeted WebRTC signaling payload to target_user_id."""
        async with self._lock:
            sockets = list(self._rooms.get(session_id, {}).get(target_user_id, set()))
        if not sockets:
            return False

        delivered = False
        dead: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(payload)
                delivered = True
            except Exception as exc:
                logger.warning(
                    "classroom_ws_relay_failed",
                    extra={
                        "session_id": str(session_id),
                        "target_user_id": str(target_user_id),
                        "error": str(exc),
                    },
                )
                dead.append(ws)

        for ws in dead:
            await self.disconnect(session_id, target_user_id, ws)
        return delivered

    def get_connected_user_ids(self, session_id: uuid.UUID) -> list[uuid.UUID]:
        """Return currently connected WebSocket participant user IDs for a session."""
        return list(self._rooms.get(session_id, {}).keys())


classroom_realtime_manager = ClassroomRealtimeManager()
