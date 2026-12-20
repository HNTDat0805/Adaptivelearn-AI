"""Dedicated WebRTC signaling & room presence WebSocket manager for Online Classrooms.

Completely separate from `/api/v1/monitoring/ws/*` and `/api/v1/teacher/ws/*`:
handles room-scoped participant notifications, targeted SDP offer/answer/ICE relay,
in-room chat broadcasts, and session termination events.

Cross-worker delivery uses Redis Pub/Sub (`rt:classroom:*`) with echo suppression
and TTL-backed Redis presence hashes, degrading cleanly to local-only delivery
when Redis is unavailable or during isolated unit tests.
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

_CLASSROOM_CHANNEL_PREFIX = "rt:classroom:"
_CLASSROOM_CHANNEL_PATTERN = "rt:classroom:*"
_CLASSROOM_PRESENCE_PREFIX = "rt:classroom:presence:"


def _classroom_channel(session_id: uuid.UUID) -> str:
    return f"{_CLASSROOM_CHANNEL_PREFIX}{session_id}"


def _classroom_presence_key(session_id: uuid.UUID) -> str:
    return f"{_CLASSROOM_PRESENCE_PREFIX}{session_id}"


class ClassroomRealtimeManager:
    """Session-scoped WebSocket broker for online classroom signaling and chat."""

    def __init__(
        self,
        *,
        broker: PubSubBroker | None = None,
        redis_svc_factory: Callable[[], RedisService | None] | None = None,
        presence_ttl_seconds: int | None = None,
    ) -> None:
        # session_id -> { user_id -> set[WebSocket] }
        self._rooms: dict[uuid.UUID, dict[uuid.UUID, set[WebSocket]]] = {}
        self._lock = asyncio.Lock()
        self._broker: PubSubBroker = broker or redis_pubsub_broker
        self._redis_svc_factory = redis_svc_factory
        self._presence_ttl_override = presence_ttl_seconds
        self._broker.register_pattern_handler(
            _CLASSROOM_CHANNEL_PATTERN, self._handle_remote_event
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
        """Deliver a Pub/Sub message originating from another worker locally."""
        if not channel.startswith(_CLASSROOM_CHANNEL_PREFIX):
            return
        raw_sid = channel[len(_CLASSROOM_CHANNEL_PREFIX) :]
        try:
            session_id = uuid.UUID(raw_sid)
        except ValueError:
            return

        kind = payload.get("kind")
        body = payload.get("body")
        if not isinstance(body, dict):
            return

        if kind == "room_broadcast":
            raw_exclude = payload.get("exclude_user_id")
            exclude_uid: uuid.UUID | None = None
            if raw_exclude:
                try:
                    exclude_uid = uuid.UUID(str(raw_exclude))
                except ValueError:
                    exclude_uid = None
            await self._broadcast_local(session_id, body, exclude_user_id=exclude_uid)
        elif kind == "user_direct":
            raw_target = payload.get("target_user_id")
            if not raw_target:
                return
            try:
                target_uid = uuid.UUID(str(raw_target))
            except ValueError:
                return
            await self._send_to_user_local(session_id, target_uid, body)

    def _presence_field(self, user_id: uuid.UUID) -> str:
        return f"{self._broker.instance_id}:{user_id}"

    async def refresh_presence(self, session_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Refresh TTL-backed Redis presence entry for a connected user."""
        redis_svc = self._resolve_redis_svc()
        if redis_svc is None:
            return
        ttl = self._presence_ttl()
        expires_at = time.time() + ttl
        await redis_svc.hset_with_expiry(
            _classroom_presence_key(session_id),
            self._presence_field(user_id),
            f"{expires_at:.3f}",
            ttl_seconds=ttl,
        )

    async def _get_remote_active_user_ids(
        self, session_id: uuid.UUID
    ) -> set[uuid.UUID]:
        redis_svc = self._resolve_redis_svc()
        if redis_svc is None:
            return set()
        raw = await redis_svc.hgetall(_classroom_presence_key(session_id))
        if not raw:
            return set()
        now = time.time()
        active: set[uuid.UUID] = set()
        stale_fields: list[str] = []
        for field, val in raw.items():
            try:
                exp = float(val)
            except ValueError:
                stale_fields.append(field)
                continue
            if exp <= now:
                stale_fields.append(field)
                continue
            if ":" not in field:
                stale_fields.append(field)
                continue
            _, uid_str = field.rsplit(":", 1)
            try:
                active.add(uuid.UUID(uid_str))
            except ValueError:
                stale_fields.append(field)
        if stale_fields:
            await redis_svc.hdel(_classroom_presence_key(session_id), *stale_fields)
        return active

    async def connect(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        websocket: WebSocket,
    ) -> list[uuid.UUID]:
        """Register an authorized client socket and return current peer IDs."""
        async with self._lock:
            peers = self._rooms.setdefault(session_id, {})
            existing_local = {uid for uid in peers if uid != user_id}
            peers.setdefault(user_id, set()).add(websocket)

        await self.refresh_presence(session_id, user_id)
        remote_peers = await self._get_remote_active_user_ids(session_id)
        existing_user_ids = list((existing_local | remote_peers) - {user_id})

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
        local_became_empty = False
        async with self._lock:
            peers = self._rooms.get(session_id)
            if peers and user_id in peers:
                peers[user_id].discard(websocket)
                if not peers[user_id]:
                    del peers[user_id]
                    local_became_empty = True
                if not peers:
                    del self._rooms[session_id]

        became_empty = local_became_empty
        if local_became_empty:
            redis_svc = self._resolve_redis_svc()
            if redis_svc is not None:
                await redis_svc.hdel(
                    _classroom_presence_key(session_id),
                    self._presence_field(user_id),
                )
                still_remote = await self._get_remote_active_user_ids(session_id)
                if user_id in still_remote:
                    became_empty = False

        logger.info(
            "classroom_ws_disconnected",
            extra={
                "session_id": str(session_id),
                "user_id": str(user_id),
                "user_fully_disconnected": became_empty,
            },
        )
        return became_empty

    async def _broadcast_local(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
        *,
        exclude_user_id: uuid.UUID | None = None,
    ) -> None:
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

    async def broadcast_to_room(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
        *,
        exclude_user_id: uuid.UUID | None = None,
    ) -> None:
        """Broadcast an event payload to all connected participants across workers."""
        await self._broadcast_local(
            session_id, payload, exclude_user_id=exclude_user_id
        )
        await self._broker.publish(
            _classroom_channel(session_id),
            {
                "kind": "room_broadcast",
                "exclude_user_id": (
                    str(exclude_user_id) if exclude_user_id is not None else None
                ),
                "body": payload,
            },
        )

    async def _send_to_user_local(
        self,
        session_id: uuid.UUID,
        target_user_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> bool:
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

    async def send_to_user(
        self,
        session_id: uuid.UUID,
        target_user_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> bool:
        """Relay a targeted WebRTC signaling payload locally and across workers."""
        local_delivered = await self._send_to_user_local(
            session_id, target_user_id, payload
        )
        published = await self._broker.publish(
            _classroom_channel(session_id),
            {
                "kind": "user_direct",
                "target_user_id": str(target_user_id),
                "body": payload,
            },
        )
        return local_delivered or published

    def get_connected_user_ids(self, session_id: uuid.UUID) -> list[uuid.UUID]:
        """Return locally connected WebSocket participant user IDs for a session."""
        return list(self._rooms.get(session_id, {}).keys())

    async def get_connected_user_ids_async(
        self, session_id: uuid.UUID
    ) -> list[uuid.UUID]:
        """Return connected participant user IDs across all active worker instances."""
        local_ids = set(self._rooms.get(session_id, {}).keys())
        remote_ids = await self._get_remote_active_user_ids(session_id)
        return list(local_ids | remote_ids)


classroom_realtime_manager = ClassroomRealtimeManager()
