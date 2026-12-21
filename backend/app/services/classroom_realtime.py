"""Dedicated WebRTC signaling & room presence WebSocket manager for Online Classrooms.

Completely separate from `/api/v1/monitoring/ws/*` and `/api/v1/teacher/ws/*`:
handles room-scoped participant notifications, targeted SDP offer/answer/ICE relay,
in-room chat broadcasts, and session termination events.

Supports multi-worker deployments via Redis Pub/Sub and a TTL-backed Redis presence
hash, with graceful degradation to in-memory delivery when Redis is unavailable or
when running in test / in-memory fallback environments.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

from fastapi import WebSocket
from redis.asyncio import Redis

from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.redis import get_raw_redis_client

logger = logging.getLogger(__name__)

_CLASSROOM_BUS_CHANNEL = "classroom:ws:bus"
_PRESENCE_KEY_PREFIX = "classroom:ws:presence:"
_PRESENCE_TTL_SECONDS = 120


def _presence_key(session_id: uuid.UUID) -> str:
    return f"{_PRESENCE_KEY_PREFIX}{session_id}"


def _parse_uuid(raw: Any) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError):
        return None


class ClassroomRealtimeManager:
    """Session-scoped WebSocket broker for online classroom signaling and chat."""

    def __init__(
        self,
        *,
        redis_client: Any | None = None,
        pubsub_client_factory: Callable[[], Any] | None = None,
        settings: Settings | None = None,
        worker_id: str | None = None,
    ) -> None:
        # session_id -> { user_id -> set[WebSocket] }
        self._rooms: dict[uuid.UUID, dict[uuid.UUID, set[WebSocket]]] = {}
        self._lock = asyncio.Lock()
        self._worker_id = worker_id or uuid.uuid4().hex
        self._redis_client = redis_client
        self._pubsub_client_factory = pubsub_client_factory
        self._settings = settings
        self._subscriber_task: asyncio.Task[None] | None = None
        self._subscriber_ready = asyncio.Event()
        self._pubsub_client: Any | None = None
        self._pubsub_obj: Any | None = None
        self._shutdown_requested = False

    def configure_settings(self, settings: Settings | None) -> None:
        """Bind active application settings (e.g. from FastAPI app factory)."""
        self._settings = settings

    def _get_settings(self) -> Settings:
        return self._settings or get_settings()

    def _is_redis_enabled(self) -> bool:
        if self._redis_client is not None or self._pubsub_client_factory is not None:
            return True
        cfg = self._get_settings()
        return cfg.APP_ENV != "test" and not cfg.uses_vercel_inmemory_redis_fallback

    def _get_cmd_client(self) -> Any | None:
        if not self._is_redis_enabled():
            return None
        if self._redis_client is not None:
            return self._redis_client
        try:
            return get_raw_redis_client(self._get_settings())
        except Exception as exc:
            logger.warning(
                "classroom_ws_redis_client_unavailable",
                extra={"error": str(exc)},
            )
            return None

    def _create_pubsub_client(self) -> Any:
        if self._pubsub_client_factory is not None:
            return self._pubsub_client_factory()
        cfg = self._get_settings()
        return Redis.from_url(
            cfg.effective_redis_url,
            socket_connect_timeout=cfg.REDIS_SOCKET_CONNECT_TIMEOUT,
            socket_timeout=None,
            decode_responses=True,
        )

    async def ensure_pubsub_started(self) -> None:
        """Lazily start the per-worker Redis Pub/Sub subscriber task."""
        if not self._is_redis_enabled():
            return
        self._shutdown_requested = False
        if self._subscriber_task is not None and not self._subscriber_task.done():
            return
        self._subscriber_ready = asyncio.Event()
        self._subscriber_task = asyncio.create_task(
            self._run_subscriber_loop(),
            name=f"classroom-ws-pubsub-{self._worker_id[:8]}",
        )
        try:
            await asyncio.wait_for(self._subscriber_ready.wait(), timeout=2.0)
        except TimeoutError:
            logger.warning("classroom_ws_pubsub_subscribe_timeout")

    async def _run_subscriber_loop(self) -> None:
        backoff = 1.0
        while not self._shutdown_requested:
            pubsub_client: Any | None = None
            pubsub: Any | None = None
            try:
                pubsub_client = self._create_pubsub_client()
                pubsub = pubsub_client.pubsub()
                await pubsub.subscribe(_CLASSROOM_BUS_CHANNEL)
                self._pubsub_client = pubsub_client
                self._pubsub_obj = pubsub
                self._subscriber_ready.set()
                backoff = 1.0

                async for message in pubsub.listen():
                    if self._shutdown_requested:
                        break
                    if not isinstance(message, dict):
                        continue
                    if message.get("type") != "message":
                        continue
                    raw_data = message.get("data")
                    if not raw_data:
                        continue
                    await self._handle_bus_message(raw_data)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                if not self._shutdown_requested:
                    logger.warning(
                        "classroom_ws_pubsub_loop_error",
                        extra={"error": str(exc), "retry_in_seconds": backoff},
                    )
            finally:
                if pubsub is not None:
                    with contextlib.suppress(Exception):
                        await pubsub.unsubscribe(_CLASSROOM_BUS_CHANNEL)
                    with contextlib.suppress(Exception):
                        await pubsub.aclose()
                if pubsub_client is not None:
                    with contextlib.suppress(Exception):
                        await pubsub_client.aclose()
                self._pubsub_obj = None
                self._pubsub_client = None

            if not self._shutdown_requested:
                try:
                    await asyncio.sleep(backoff)
                except asyncio.CancelledError:
                    break
                backoff = min(backoff * 2.0, 5.0)

    async def _handle_bus_message(self, raw_data: Any) -> None:
        try:
            envelope = (
                json.loads(raw_data)
                if isinstance(raw_data, (str, bytes, bytearray))
                else raw_data
            )
        except (TypeError, json.JSONDecodeError):
            return

        if not isinstance(envelope, dict):
            return
        if envelope.get("origin_worker") == self._worker_id:
            return

        session_id = _parse_uuid(envelope.get("session_id"))
        payload = envelope.get("payload")
        if session_id is None or not isinstance(payload, dict):
            return

        kind = envelope.get("kind")
        if kind == "broadcast":
            exclude_uid = _parse_uuid(envelope.get("exclude_user_id"))
            await self._deliver_local_broadcast(
                session_id,
                payload,
                exclude_user_id=exclude_uid,
            )
        elif kind == "direct":
            target_uid = _parse_uuid(envelope.get("target_user_id"))
            if target_uid is not None:
                await self._deliver_local_direct(session_id, target_uid, payload)

    def _presence_field(self, user_id: uuid.UUID) -> str:
        return f"{self._worker_id}:{user_id}"

    async def _read_fresh_remote_presence(
        self,
        session_id: uuid.UUID,
        *,
        exclude_user_id: uuid.UUID | None = None,
    ) -> list[uuid.UUID]:
        client = self._get_cmd_client()
        if client is None:
            return []
        key = _presence_key(session_id)
        try:
            raw_entries = await client.hgetall(key)
        except Exception as exc:
            logger.warning(
                "classroom_ws_presence_read_failed",
                extra={"session_id": str(session_id), "error": str(exc)},
            )
            return []

        if not isinstance(raw_entries, dict) or not raw_entries:
            return []

        now = time.time()
        fresh_users: set[uuid.UUID] = set()
        stale_fields: list[str] = []

        for raw_field, raw_ts in raw_entries.items():
            field = (
                raw_field.decode()
                if isinstance(raw_field, (bytes, bytearray))
                else str(raw_field)
            )
            ts_str = (
                raw_ts.decode()
                if isinstance(raw_ts, (bytes, bytearray))
                else str(raw_ts)
            )
            try:
                ts_val = float(ts_str)
            except (TypeError, ValueError):
                stale_fields.append(field)
                continue
            if now - ts_val > _PRESENCE_TTL_SECONDS:
                stale_fields.append(field)
                continue
            if ":" not in field:
                stale_fields.append(field)
                continue
            _, uid_str = field.split(":", 1)
            uid = _parse_uuid(uid_str)
            if uid is None:
                stale_fields.append(field)
                continue
            if exclude_user_id is not None and uid == exclude_user_id:
                continue
            fresh_users.add(uid)

        if stale_fields:
            with contextlib.suppress(Exception):
                await client.hdel(key, *stale_fields)

        return list(fresh_users)

    async def touch_presence(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        """Refresh the worker-scoped Redis presence timestamp for user_id."""
        client = self._get_cmd_client()
        if client is None:
            return
        key = _presence_key(session_id)
        try:
            await client.hset(key, self._presence_field(user_id), str(time.time()))
            await client.expire(key, _PRESENCE_TTL_SECONDS)
        except Exception as exc:
            logger.warning(
                "classroom_ws_presence_touch_failed",
                extra={
                    "session_id": str(session_id),
                    "user_id": str(user_id),
                    "error": str(exc),
                },
            )

    async def list_connected_user_ids(
        self,
        session_id: uuid.UUID,
    ) -> list[uuid.UUID]:
        """Return merged local + fresh Redis presence user IDs for a session."""
        async with self._lock:
            merged: set[uuid.UUID] = set(self._rooms.get(session_id, {}).keys())
        remote = await self._read_fresh_remote_presence(session_id)
        merged.update(remote)
        return list(merged)

    async def _publish_envelope(self, envelope: dict[str, Any]) -> bool:
        client = self._get_cmd_client()
        if client is None:
            return False
        try:
            await client.publish(_CLASSROOM_BUS_CHANNEL, json.dumps(envelope))
            return True
        except Exception as exc:
            logger.warning(
                "classroom_ws_publish_failed",
                extra={
                    "session_id": str(envelope.get("session_id")),
                    "kind": envelope.get("kind"),
                    "error": str(exc),
                },
            )
            return False

    async def connect(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        websocket: WebSocket,
    ) -> list[uuid.UUID]:
        """Register an authorized client socket and return current peer IDs."""
        await self.ensure_pubsub_started()
        async with self._lock:
            peers = self._rooms.setdefault(session_id, {})
            existing_set: set[uuid.UUID] = {uid for uid in peers if uid != user_id}
            peers.setdefault(user_id, set()).add(websocket)

        if self._is_redis_enabled():
            await self.touch_presence(session_id, user_id)
            remote_peers = await self._read_fresh_remote_presence(
                session_id,
                exclude_user_id=user_id,
            )
            existing_set.update(remote_peers)

        existing_user_ids = list(existing_set)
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
        if local_became_empty and self._is_redis_enabled():
            client = self._get_cmd_client()
            if client is not None:
                key = _presence_key(session_id)
                with contextlib.suppress(Exception):
                    await client.hdel(key, self._presence_field(user_id))
                remaining_users = await self._read_fresh_remote_presence(session_id)
                if user_id in remaining_users:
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

    async def _deliver_local_broadcast(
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

    async def _deliver_local_direct(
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

    async def broadcast_to_room(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
        *,
        exclude_user_id: uuid.UUID | None = None,
    ) -> None:
        """Broadcast an event payload to all connected participants in session_id."""
        await self._deliver_local_broadcast(
            session_id,
            payload,
            exclude_user_id=exclude_user_id,
        )
        if self._is_redis_enabled():
            await self._publish_envelope(
                {
                    "origin_worker": self._worker_id,
                    "kind": "broadcast",
                    "session_id": str(session_id),
                    "exclude_user_id": (
                        str(exclude_user_id) if exclude_user_id is not None else None
                    ),
                    "payload": payload,
                }
            )

    async def send_to_user(
        self,
        session_id: uuid.UUID,
        target_user_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> bool:
        """Relay a targeted WebRTC signaling payload to target_user_id."""
        delivered_local = await self._deliver_local_direct(
            session_id,
            target_user_id,
            payload,
        )
        published_remote = False
        if self._is_redis_enabled():
            published_remote = await self._publish_envelope(
                {
                    "origin_worker": self._worker_id,
                    "kind": "direct",
                    "session_id": str(session_id),
                    "target_user_id": str(target_user_id),
                    "payload": payload,
                }
            )
        return delivered_local or published_remote

    def get_connected_user_ids(self, session_id: uuid.UUID) -> list[uuid.UUID]:
        """Return currently connected local WebSocket participant user IDs."""
        return list(self._rooms.get(session_id, {}).keys())

    async def shutdown(self) -> None:
        """Cancel the background Redis Pub/Sub subscriber and close connections."""
        self._shutdown_requested = True
        task = self._subscriber_task
        self._subscriber_task = None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        if self._pubsub_obj is not None:
            with contextlib.suppress(Exception):
                await self._pubsub_obj.unsubscribe(_CLASSROOM_BUS_CHANNEL)
            with contextlib.suppress(Exception):
                await self._pubsub_obj.aclose()
            self._pubsub_obj = None
        if self._pubsub_client is not None:
            with contextlib.suppress(Exception):
                await self._pubsub_client.aclose()
            self._pubsub_client = None


classroom_realtime_manager = ClassroomRealtimeManager()
