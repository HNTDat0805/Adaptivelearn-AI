"""Ephemeral in-memory WebSocket relay for live individual exam proctoring.

Zero raw camera frames are persisted to disk or database. Frames are forwarded
strictly in memory from a student's active monitoring WebSocket to authorized
teacher inspector WebSockets ONLY while at least one teacher is inspecting.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

_EPHEMERAL_FRAME_TTL_SECONDS = 15.0


class ExamProctorRelayManager:
    """In-memory ephemeral relay between student and teacher inspect WebSockets."""

    def __init__(self) -> None:
        self._student_sockets: dict[uuid.UUID, set[WebSocket]] = {}
        self._watcher_sockets: dict[uuid.UUID, set[WebSocket]] = {}
        self._latest_frames: dict[uuid.UUID, tuple[float, dict[str, Any]]] = {}
        self._lock = asyncio.Lock()

    async def connect_student(
        self,
        session_id: uuid.UUID,
        websocket: WebSocket,
    ) -> None:
        """Register student socket and sync watcher state."""
        async with self._lock:
            self._student_sockets.setdefault(session_id, set()).add(websocket)
            watcher_count = len(self._watcher_sockets.get(session_id, set()))

        if watcher_count > 0:
            try:
                await websocket.send_json(
                    {
                        "type": "proctor_watch_state",
                        "watching": True,
                        "watcher_count": watcher_count,
                    }
                )
            except Exception as exc:
                logger.debug(
                    "proctor_relay_student_sync_failed session_id=%s error=%s",
                    session_id,
                    exc,
                )

        await self.notify_watchers(
            session_id,
            {
                "type": "student_connection_state",
                "session_id": str(session_id),
                "online": True,
            },
        )

    async def disconnect_student(
        self,
        session_id: uuid.UUID,
        websocket: WebSocket,
    ) -> None:
        """Unregister student socket and notify watchers if student went offline."""
        still_online = False
        async with self._lock:
            sockets = self._student_sockets.get(session_id)
            if sockets is not None:
                sockets.discard(websocket)
                if not sockets:
                    del self._student_sockets[session_id]
                else:
                    still_online = True

        if not still_online:
            async with self._lock:
                self._latest_frames.pop(session_id, None)
            await self.notify_watchers(
                session_id,
                {
                    "type": "student_connection_state",
                    "session_id": str(session_id),
                    "online": False,
                },
            )

    async def connect_watcher(
        self,
        session_id: uuid.UUID,
        websocket: WebSocket,
    ) -> bool:
        """Register authorized teacher inspector socket and activate student stream."""
        async with self._lock:
            self._watcher_sockets.setdefault(session_id, set()).add(websocket)
            watcher_count = len(self._watcher_sockets[session_id])
            student_online = bool(self._student_sockets.get(session_id))

        await self.send_to_student(
            session_id,
            {
                "type": "proctor_watch_state",
                "watching": True,
                "watcher_count": watcher_count,
            },
        )
        return student_online

    async def replay_latest_frame(
        self,
        session_id: uuid.UUID,
        websocket: WebSocket,
    ) -> bool:
        """Send the latest cached ephemeral live frame if fresh within TTL."""
        async with self._lock:
            cached_entry = self._latest_frames.get(session_id)
        if (
            cached_entry is not None
            and (time.monotonic() - cached_entry[0]) <= _EPHEMERAL_FRAME_TTL_SECONDS
        ):
            try:
                await websocket.send_json(cached_entry[1])
                return True
            except Exception:
                return False
        return False

    async def disconnect_watcher(
        self,
        session_id: uuid.UUID,
        websocket: WebSocket,
    ) -> None:
        """Unregister teacher inspector socket and stop frames when none remain."""
        async with self._lock:
            watchers = self._watcher_sockets.get(session_id)
            if watchers is not None:
                watchers.discard(websocket)
                if not watchers:
                    del self._watcher_sockets[session_id]
            watcher_count = len(self._watcher_sockets.get(session_id, set()))

        await self.send_to_student(
            session_id,
            {
                "type": "proctor_watch_state",
                "watching": watcher_count > 0,
                "watcher_count": watcher_count,
            },
        )

    async def forward_frame_to_watchers(
        self,
        session_id: uuid.UUID,
        frame_payload: dict[str, Any],
    ) -> int:
        """Forward ephemeral JPEG frame & live telemetry to watching teachers."""
        async with self._lock:
            self._latest_frames[session_id] = (time.monotonic(), frame_payload)
            watchers = list(self._watcher_sockets.get(session_id, set()))

        if not watchers:
            return 0

        delivered = 0
        dead: list[WebSocket] = []
        for ws in watchers:
            try:
                await ws.send_json(frame_payload)
                delivered += 1
            except Exception:
                dead.append(ws)

        if dead:
            for ws in dead:
                await self.disconnect_watcher(session_id, ws)
        return delivered

    async def notify_watchers(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> None:
        """Broadcast control or violation event to watching teachers."""
        async with self._lock:
            watchers = list(self._watcher_sockets.get(session_id, set()))

        if not watchers:
            return

        dead: list[WebSocket] = []
        for ws in watchers:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)

        if dead:
            for ws in dead:
                await self.disconnect_watcher(session_id, ws)

    async def send_to_student(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> bool:
        """Deliver a control/reminder message to the student's active WS."""
        async with self._lock:
            students = list(self._student_sockets.get(session_id, set()))

        if not students:
            return False

        delivered = False
        dead: list[WebSocket] = []
        for ws in students:
            try:
                await ws.send_json(payload)
                delivered = True
            except Exception:
                dead.append(ws)

        if dead:
            for ws in dead:
                await self.disconnect_student(session_id, ws)
        return delivered

    def is_student_online(self, session_id: uuid.UUID) -> bool:
        """Return True if student monitoring WS is currently connected."""
        return bool(self._student_sockets.get(session_id))

    def get_watcher_count(self, session_id: uuid.UUID) -> int:
        """Return number of teachers currently inspecting this session."""
        return len(self._watcher_sockets.get(session_id, set()))


exam_proctor_relay = ExamProctorRelayManager()
