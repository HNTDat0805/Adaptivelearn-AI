"""Ephemeral WebSocket relay for live individual exam proctoring.

Zero raw camera frames are persisted to disk or database. Frames are forwarded
strictly in memory (and across worker processes via Redis Pub/Sub) from a
student's active monitoring WebSocket to authorized teacher inspector
WebSockets ONLY while at least one teacher is inspecting.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

from fastapi import WebSocket

from backend.app.core.config import get_settings
from backend.app.infrastructure.redis import RedisService
from backend.app.infrastructure.redis_pubsub import PubSubBroker, redis_pubsub_broker

logger = logging.getLogger(__name__)

_PROCTOR_CHANNEL_PREFIX = "rt:proctor:"
_PROCTOR_CHANNEL_PATTERN = "rt:proctor:*"
_PROCTOR_STUDENTS_KEY_PREFIX = "rt:proctor:students:"
_PROCTOR_WATCHERS_KEY_PREFIX = "rt:proctor:watchers:"


def _proctor_channel(session_id: uuid.UUID) -> str:
    return f"{_PROCTOR_CHANNEL_PREFIX}{session_id}"


def _students_presence_key(session_id: uuid.UUID) -> str:
    return f"{_PROCTOR_STUDENTS_KEY_PREFIX}{session_id}"


def _watchers_presence_key(session_id: uuid.UUID) -> str:
    return f"{_PROCTOR_WATCHERS_KEY_PREFIX}{session_id}"


class ExamProctorRelayManager:
    """Ephemeral relay between student and teacher inspect WS across workers."""

    def __init__(
        self,
        *,
        broker: PubSubBroker | None = None,
        redis_svc_factory: Callable[[], RedisService | None] | None = None,
        presence_ttl_seconds: int | None = None,
    ) -> None:
        self._student_sockets: dict[uuid.UUID, set[WebSocket]] = {}
        self._watcher_sockets: dict[uuid.UUID, set[WebSocket]] = {}
        self._lock = asyncio.Lock()
        self._broker: PubSubBroker = broker or redis_pubsub_broker
        self._redis_svc_factory = redis_svc_factory
        self._presence_ttl_override = presence_ttl_seconds
        self._broker.register_pattern_handler(
            _PROCTOR_CHANNEL_PATTERN, self._handle_remote_event
        )

    def _presence_ttl(self) -> int:
        if self._presence_ttl_override is not None:
            return max(10, self._presence_ttl_override)
        return max(10, int(get_settings().REDIS_PRESENCE_TTL_SECONDS))

    def _resolve_redis_svc(self) -> RedisService | None:
        if self._redis_svc_factory is not None:
            return self._redis_svc_factory()
        active: RedisService | None = getattr(
            self._broker, "active_redis_service", None
        )
        return active

    async def _handle_remote_event(self, channel: str, payload: dict[str, Any]) -> None:
        """Deliver ephemeral proctor relay messages from peer workers locally."""
        if not channel.startswith(_PROCTOR_CHANNEL_PREFIX):
            return
        raw_sid = channel[len(_PROCTOR_CHANNEL_PREFIX) :]
        try:
            session_id = uuid.UUID(raw_sid)
        except ValueError:
            return

        kind = payload.get("kind")
        body = payload.get("body")
        if not isinstance(body, dict):
            return

        if kind in ("live_frame", "watcher_event"):
            await self._notify_watchers_local(session_id, body)
        elif kind == "student_control":
            await self._send_to_student_local(session_id, body)

    async def _sync_presence_count(self, key: str, count: int) -> None:
        redis_svc = self._resolve_redis_svc()
        if redis_svc is None:
            return
        if count <= 0:
            await redis_svc.hdel(key, self._broker.instance_id)
            return
        ttl = self._presence_ttl()
        expires_at = time.time() + ttl
        await redis_svc.hset_with_expiry(
            key,
            self._broker.instance_id,
            f"{count}:{expires_at:.3f}",
            ttl_seconds=ttl,
        )

    async def _sum_remote_presence_counts(self, key: str) -> int:
        redis_svc = self._resolve_redis_svc()
        if redis_svc is None:
            return 0
        raw = await redis_svc.hgetall(key)
        if not raw:
            return 0
        now = time.time()
        total = 0
        stale: list[str] = []
        for field, val in raw.items():
            if field == self._broker.instance_id:
                continue
            try:
                cnt_str, exp_str = val.split(":", 1)
                cnt = int(cnt_str)
                exp = float(exp_str)
            except ValueError:
                stale.append(field)
                continue
            if exp <= now or cnt <= 0:
                stale.append(field)
                continue
            total += cnt
        if stale:
            await redis_svc.hdel(key, *stale)
        return total

    async def refresh_student_presence(self, session_id: uuid.UUID) -> None:
        """Refresh TTL-backed presence entry for a connected student socket."""
        async with self._lock:
            local_count = len(self._student_sockets.get(session_id, set()))
        if local_count > 0:
            await self._sync_presence_count(
                _students_presence_key(session_id), local_count
            )

    async def refresh_watcher_presence(self, session_id: uuid.UUID) -> None:
        """Refresh TTL-backed presence entry for connected teacher inspectors."""
        async with self._lock:
            local_count = len(self._watcher_sockets.get(session_id, set()))
        if local_count > 0:
            await self._sync_presence_count(
                _watchers_presence_key(session_id), local_count
            )

    async def connect_student(
        self,
        session_id: uuid.UUID,
        websocket: WebSocket,
    ) -> None:
        """Register student socket and sync watcher state across workers."""
        async with self._lock:
            self._student_sockets.setdefault(session_id, set()).add(websocket)
            local_students = len(self._student_sockets[session_id])
            local_watchers = len(self._watcher_sockets.get(session_id, set()))

        await self._sync_presence_count(
            _students_presence_key(session_id), local_students
        )
        remote_watchers = await self._sum_remote_presence_counts(
            _watchers_presence_key(session_id)
        )
        watcher_count = local_watchers + remote_watchers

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
        """Unregister student socket and notify watchers if fully offline."""
        still_local = False
        remaining_local = 0
        async with self._lock:
            sockets = self._student_sockets.get(session_id)
            if sockets is not None:
                sockets.discard(websocket)
                if not sockets:
                    del self._student_sockets[session_id]
                else:
                    still_local = True
                    remaining_local = len(sockets)

        await self._sync_presence_count(
            _students_presence_key(session_id), remaining_local
        )
        if not still_local:
            remote_students = await self._sum_remote_presence_counts(
                _students_presence_key(session_id)
            )
            if remote_students == 0:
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
        """Register authorized teacher inspector socket and activate stream."""
        async with self._lock:
            self._watcher_sockets.setdefault(session_id, set()).add(websocket)
            local_watchers = len(self._watcher_sockets[session_id])
            local_student_online = bool(self._student_sockets.get(session_id))

        await self._sync_presence_count(
            _watchers_presence_key(session_id), local_watchers
        )
        remote_watchers = await self._sum_remote_presence_counts(
            _watchers_presence_key(session_id)
        )
        total_watchers = local_watchers + remote_watchers
        student_online = local_student_online or (
            await self._sum_remote_presence_counts(_students_presence_key(session_id))
            > 0
        )

        await self.send_to_student(
            session_id,
            {
                "type": "proctor_watch_state",
                "watching": True,
                "watcher_count": total_watchers,
            },
        )
        return student_online

    async def disconnect_watcher(
        self,
        session_id: uuid.UUID,
        websocket: WebSocket,
    ) -> None:
        """Unregister teacher inspector socket and stop frames when none remain."""
        remaining_local = 0
        async with self._lock:
            watchers = self._watcher_sockets.get(session_id)
            if watchers is not None:
                watchers.discard(websocket)
                if not watchers:
                    del self._watcher_sockets[session_id]
                else:
                    remaining_local = len(watchers)

        await self._sync_presence_count(
            _watchers_presence_key(session_id), remaining_local
        )
        remote_watchers = await self._sum_remote_presence_counts(
            _watchers_presence_key(session_id)
        )
        total_watchers = remaining_local + remote_watchers

        await self.send_to_student(
            session_id,
            {
                "type": "proctor_watch_state",
                "watching": total_watchers > 0,
                "watcher_count": total_watchers,
            },
        )

    async def _notify_watchers_local(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> int:
        async with self._lock:
            watchers = list(self._watcher_sockets.get(session_id, set()))

        if not watchers:
            return 0

        delivered = 0
        dead: list[WebSocket] = []
        for ws in watchers:
            try:
                await ws.send_json(payload)
                delivered += 1
            except Exception:
                dead.append(ws)

        if dead:
            for ws in dead:
                await self.disconnect_watcher(session_id, ws)
        return delivered

    async def forward_frame_to_watchers(
        self,
        session_id: uuid.UUID,
        frame_payload: dict[str, Any],
    ) -> int:
        """Forward ephemeral JPEG frame & live telemetry locally and via Pub/Sub."""
        delivered = await self._notify_watchers_local(session_id, frame_payload)
        published = await self._broker.publish(
            _proctor_channel(session_id),
            {"kind": "live_frame", "body": frame_payload},
        )
        return delivered if delivered > 0 else (1 if published else 0)

    async def notify_watchers(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> None:
        """Broadcast control or violation event to watching teachers across workers."""
        await self._notify_watchers_local(session_id, payload)
        await self._broker.publish(
            _proctor_channel(session_id),
            {"kind": "watcher_event", "body": payload},
        )

    async def _send_to_student_local(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> bool:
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

    async def send_to_student(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> bool:
        """Deliver a control/reminder message to student WS locally and via Pub/Sub."""
        local_delivered = await self._send_to_student_local(session_id, payload)
        published = await self._broker.publish(
            _proctor_channel(session_id),
            {"kind": "student_control", "body": payload},
        )
        return local_delivered or published

    def is_student_online(self, session_id: uuid.UUID) -> bool:
        """Return True if student monitoring WS is connected on this worker."""
        return bool(self._student_sockets.get(session_id))

    async def is_student_online_async(self, session_id: uuid.UUID) -> bool:
        """Return True if student monitoring WS is connected on any active worker."""
        if self._student_sockets.get(session_id):
            return True
        return (
            await self._sum_remote_presence_counts(_students_presence_key(session_id))
            > 0
        )

    def get_watcher_count(self, session_id: uuid.UUID) -> int:
        """Return number of local teachers currently inspecting this session."""
        return len(self._watcher_sockets.get(session_id, set()))

    async def get_watcher_count_async(self, session_id: uuid.UUID) -> int:
        """Return number of teachers inspecting this session across all workers."""
        local_count = len(self._watcher_sockets.get(session_id, set()))
        remote_count = await self._sum_remote_presence_counts(
            _watchers_presence_key(session_id)
        )
        return local_count + remote_count


exam_proctor_relay = ExamProctorRelayManager()
