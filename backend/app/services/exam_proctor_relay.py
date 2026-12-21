"""Ephemeral WebSocket relay for live individual exam proctoring.

Zero raw camera frames are persisted to disk or database. Frames and WebRTC
signaling messages are forwarded strictly in memory (and across Uvicorn workers
via Redis Pub/Sub + TTL presence hashes when Redis is enabled) from a student's
active monitoring WebSocket to authorized teacher inspector WebSockets ONLY
while at least one teacher is inspecting.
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

_EPHEMERAL_FRAME_TTL_SECONDS = 15.0
_PROCTOR_BUS_CHANNEL = "proctor:ws:bus"
_STUDENT_PRESENCE_PREFIX = "proctor:ws:students:"
_WATCHER_PRESENCE_PREFIX = "proctor:ws:watchers:"
_PRESENCE_TTL_SECONDS = 120


def _student_key(session_id: uuid.UUID) -> str:
    return f"{_STUDENT_PRESENCE_PREFIX}{session_id}"


def _watcher_key(session_id: uuid.UUID) -> str:
    return f"{_WATCHER_PRESENCE_PREFIX}{session_id}"


def _parse_uuid(raw: Any) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError):
        return None


class ExamProctorRelayManager:
    """Multi-worker ephemeral relay between student and teacher inspect WebSockets."""

    def __init__(
        self,
        *,
        redis_client: Any | None = None,
        pubsub_client_factory: Callable[[], Any] | None = None,
        settings: Settings | None = None,
        worker_id: str | None = None,
    ) -> None:
        self._student_sockets: dict[uuid.UUID, set[WebSocket]] = {}
        self._watchers: dict[uuid.UUID, dict[str, WebSocket]] = {}
        self._latest_frames: dict[uuid.UUID, tuple[float, dict[str, Any]]] = {}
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
                "proctor_relay_redis_client_unavailable",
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
            name=f"proctor-ws-pubsub-{self._worker_id[:8]}",
        )
        try:
            await asyncio.wait_for(self._subscriber_ready.wait(), timeout=2.0)
        except TimeoutError:
            logger.warning("proctor_relay_pubsub_subscribe_timeout")

    async def _run_subscriber_loop(self) -> None:
        backoff = 1.0
        while not self._shutdown_requested:
            pubsub_client: Any | None = None
            pubsub: Any | None = None
            try:
                pubsub_client = self._create_pubsub_client()
                pubsub = pubsub_client.pubsub()
                await pubsub.subscribe(_PROCTOR_BUS_CHANNEL)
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
                        "proctor_relay_pubsub_loop_error",
                        extra={"error": str(exc), "retry_in_seconds": backoff},
                    )
            finally:
                if pubsub is not None:
                    with contextlib.suppress(Exception):
                        await pubsub.unsubscribe(_PROCTOR_BUS_CHANNEL)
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
        if kind == "to_student":
            await self._deliver_local_student(session_id, payload)
        elif kind == "to_watchers":
            await self._deliver_local_watchers(session_id, payload)
        elif kind == "to_watcher":
            watcher_id = str(envelope.get("watcher_id") or "")
            if watcher_id:
                await self._deliver_local_watcher(session_id, watcher_id, payload)
        elif kind == "live_frame":
            async with self._lock:
                self._latest_frames[session_id] = (time.monotonic(), payload)
            await self._deliver_local_watchers(session_id, payload)

    async def _publish_envelope(self, envelope: dict[str, Any]) -> bool:
        client = self._get_cmd_client()
        if client is None:
            return False
        try:
            await client.publish(_PROCTOR_BUS_CHANNEL, json.dumps(envelope))
            return True
        except Exception as exc:
            logger.warning(
                "proctor_relay_publish_failed",
                extra={
                    "session_id": str(envelope.get("session_id")),
                    "kind": envelope.get("kind"),
                    "error": str(exc),
                },
            )
            return False

    async def _read_fresh_hash_fields(self, key: str) -> list[str]:
        client = self._get_cmd_client()
        if client is None:
            return []
        try:
            raw_entries = await client.hgetall(key)
        except Exception as exc:
            logger.warning(
                "proctor_relay_presence_read_failed",
                extra={"key": key, "error": str(exc)},
            )
            return []
        if not isinstance(raw_entries, dict) or not raw_entries:
            return []

        now = time.time()
        fresh: list[str] = []
        stale: list[str] = []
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
                stale.append(field)
                continue
            if now - ts_val > _PRESENCE_TTL_SECONDS:
                stale.append(field)
                continue
            fresh.append(field)

        if stale:
            with contextlib.suppress(Exception):
                await client.hdel(key, *stale)
        return fresh

    async def touch_student_presence(self, session_id: uuid.UUID) -> None:
        """Refresh the worker-scoped Redis presence timestamp for a student socket."""
        client = self._get_cmd_client()
        if client is None:
            return
        key = _student_key(session_id)
        try:
            await client.hset(key, self._worker_id, str(time.time()))
            await client.expire(key, _PRESENCE_TTL_SECONDS)
        except Exception as exc:
            logger.warning(
                "proctor_relay_student_presence_touch_failed",
                extra={"session_id": str(session_id), "error": str(exc)},
            )

    async def touch_watcher_presence(
        self, session_id: uuid.UUID, watcher_id: str
    ) -> None:
        """Refresh the worker-scoped Redis presence timestamp for a watcher socket."""
        client = self._get_cmd_client()
        if client is None:
            return
        key = _watcher_key(session_id)
        try:
            await client.hset(key, f"{self._worker_id}:{watcher_id}", str(time.time()))
            await client.expire(key, _PRESENCE_TTL_SECONDS)
        except Exception as exc:
            logger.warning(
                "proctor_relay_watcher_presence_touch_failed",
                extra={"session_id": str(session_id), "error": str(exc)},
            )

    async def _list_all_watcher_ids(self, session_id: uuid.UUID) -> list[str]:
        async with self._lock:
            merged: set[str] = set(self._watchers.get(session_id, {}).keys())
        if self._is_redis_enabled():
            fields = await self._read_fresh_hash_fields(_watcher_key(session_id))
            for field in fields:
                if ":" in field:
                    _, wid = field.split(":", 1)
                    if wid:
                        merged.add(wid)
        return sorted(merged)

    async def list_watcher_ids(self, session_id: uuid.UUID) -> list[str]:
        """Return merged local and fresh Redis watcher IDs for session_id."""
        return await self._list_all_watcher_ids(session_id)

    async def is_student_online_async(self, session_id: uuid.UUID) -> bool:
        """Return True if student monitoring WS is active on any worker."""
        if self._student_sockets.get(session_id):
            return True
        if not self._is_redis_enabled():
            return False
        fields = await self._read_fresh_hash_fields(_student_key(session_id))
        return len(fields) > 0

    async def get_online_session_ids(
        self, session_ids: list[uuid.UUID]
    ) -> set[uuid.UUID]:
        """Return subset of session_ids with an active student WS on any worker."""
        if not session_ids:
            return set()
        online: set[uuid.UUID] = {
            sid for sid in session_ids if self._student_sockets.get(sid)
        }
        if not self._is_redis_enabled():
            return online
        remaining = [sid for sid in session_ids if sid not in online]
        for sid in remaining:
            if await self._read_fresh_hash_fields(_student_key(sid)):
                online.add(sid)
        return online

    async def connect_student(
        self,
        session_id: uuid.UUID,
        websocket: WebSocket,
        *,
        ice_servers: list[dict[str, Any]] | None = None,
    ) -> None:
        """Register student socket and sync active watchers across workers."""
        await self.ensure_pubsub_started()
        async with self._lock:
            self._student_sockets.setdefault(session_id, set()).add(websocket)

        if self._is_redis_enabled():
            await self.touch_student_presence(session_id)

        watcher_ids = await self._list_all_watcher_ids(session_id)
        if watcher_ids:
            payload: dict[str, Any] = {
                "type": "proctor_watch_state",
                "watching": True,
                "watcher_count": len(watcher_ids),
                "watcher_ids": watcher_ids,
            }
            if ice_servers is not None:
                payload["ice_servers"] = ice_servers
            try:
                await websocket.send_json(payload)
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
        local_still_online = False
        async with self._lock:
            sockets = self._student_sockets.get(session_id)
            if sockets is not None:
                sockets.discard(websocket)
                if not sockets:
                    del self._student_sockets[session_id]
                else:
                    local_still_online = True

        still_online = local_still_online
        if not local_still_online and self._is_redis_enabled():
            client = self._get_cmd_client()
            if client is not None:
                with contextlib.suppress(Exception):
                    await client.hdel(_student_key(session_id), self._worker_id)
            if await self._read_fresh_hash_fields(_student_key(session_id)):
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
        *,
        watcher_id: str | None = None,
        ice_servers: list[dict[str, Any]] | None = None,
    ) -> bool:
        """Register authorized teacher inspector socket and activate student stream."""
        await self.ensure_pubsub_started()
        resolved_wid = watcher_id or str(id(websocket))
        async with self._lock:
            self._watchers.setdefault(session_id, {})[resolved_wid] = websocket

        if self._is_redis_enabled():
            await self.touch_watcher_presence(session_id, resolved_wid)

        watcher_ids = await self._list_all_watcher_ids(session_id)
        student_online = await self.is_student_online_async(session_id)

        payload: dict[str, Any] = {
            "type": "proctor_watch_state",
            "watching": True,
            "watcher_count": len(watcher_ids),
            "watcher_ids": watcher_ids,
        }
        if ice_servers is not None:
            payload["ice_servers"] = ice_servers
        await self.send_to_student(session_id, payload)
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
        *,
        watcher_id: str | None = None,
    ) -> None:
        """Unregister teacher inspector socket and stop frames when none remain."""
        removed_ids: list[str] = []
        async with self._lock:
            watchers = self._watchers.get(session_id)
            if watchers is not None:
                if watcher_id and watchers.get(watcher_id) is websocket:
                    del watchers[watcher_id]
                    removed_ids.append(watcher_id)
                else:
                    for wid, ws in list(watchers.items()):
                        if ws is websocket:
                            del watchers[wid]
                            removed_ids.append(wid)
                if not watchers:
                    del self._watchers[session_id]

        if self._is_redis_enabled():
            client = self._get_cmd_client()
            if client is not None and removed_ids:
                fields = [f"{self._worker_id}:{wid}" for wid in removed_ids]
                with contextlib.suppress(Exception):
                    await client.hdel(_watcher_key(session_id), *fields)

        watcher_ids = await self._list_all_watcher_ids(session_id)
        await self.send_to_student(
            session_id,
            {
                "type": "proctor_watch_state",
                "watching": len(watcher_ids) > 0,
                "watcher_count": len(watcher_ids),
                "watcher_ids": watcher_ids,
            },
        )

    async def _deliver_local_watchers(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> int:
        async with self._lock:
            targets = list(self._watchers.get(session_id, {}).items())
        if not targets:
            return 0

        delivered = 0
        dead: list[tuple[str, WebSocket]] = []
        for wid, ws in targets:
            try:
                await ws.send_json(payload)
                delivered += 1
            except Exception:
                dead.append((wid, ws))

        for wid, ws in dead:
            await self.disconnect_watcher(session_id, ws, watcher_id=wid)
        return delivered

    async def _deliver_local_watcher(
        self,
        session_id: uuid.UUID,
        watcher_id: str,
        payload: dict[str, Any],
    ) -> bool:
        async with self._lock:
            ws = self._watchers.get(session_id, {}).get(watcher_id)
        if ws is None:
            return False
        try:
            await ws.send_json(payload)
            return True
        except Exception:
            await self.disconnect_watcher(session_id, ws, watcher_id=watcher_id)
            return False

    async def _deliver_local_student(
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

        for ws in dead:
            await self.disconnect_student(session_id, ws)
        return delivered

    async def forward_frame_to_watchers(
        self,
        session_id: uuid.UUID,
        frame_payload: dict[str, Any],
    ) -> int:
        """Forward ephemeral JPEG frame & live telemetry to watching teachers."""
        async with self._lock:
            self._latest_frames[session_id] = (time.monotonic(), frame_payload)

        delivered = await self._deliver_local_watchers(session_id, frame_payload)
        if self._is_redis_enabled():
            await self._publish_envelope(
                {
                    "origin_worker": self._worker_id,
                    "kind": "live_frame",
                    "session_id": str(session_id),
                    "payload": frame_payload,
                }
            )
        return delivered

    async def notify_watchers(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> None:
        """Broadcast control or violation event to watching teachers."""
        await self._deliver_local_watchers(session_id, payload)
        if self._is_redis_enabled():
            await self._publish_envelope(
                {
                    "origin_worker": self._worker_id,
                    "kind": "to_watchers",
                    "session_id": str(session_id),
                    "payload": payload,
                }
            )

    async def send_to_watcher(
        self,
        session_id: uuid.UUID,
        watcher_id: str,
        payload: dict[str, Any],
    ) -> bool:
        """Deliver a targeted WebRTC signaling payload to one inspector watcher."""
        delivered_local = await self._deliver_local_watcher(
            session_id, watcher_id, payload
        )
        published_remote = False
        if self._is_redis_enabled():
            published_remote = await self._publish_envelope(
                {
                    "origin_worker": self._worker_id,
                    "kind": "to_watcher",
                    "session_id": str(session_id),
                    "watcher_id": watcher_id,
                    "payload": payload,
                }
            )
        return delivered_local or published_remote

    async def send_to_student(
        self,
        session_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> bool:
        """Deliver a control/reminder/signaling message to the student's active WS."""
        delivered_local = await self._deliver_local_student(session_id, payload)
        published_remote = False
        if self._is_redis_enabled():
            published_remote = await self._publish_envelope(
                {
                    "origin_worker": self._worker_id,
                    "kind": "to_student",
                    "session_id": str(session_id),
                    "payload": payload,
                }
            )
        return delivered_local or published_remote

    def is_student_online(self, session_id: uuid.UUID) -> bool:
        """Return True if student monitoring WS is connected on this worker."""
        return bool(self._student_sockets.get(session_id))

    def get_watcher_count(self, session_id: uuid.UUID) -> int:
        """Return number of local teachers currently inspecting this session."""
        return len(self._watchers.get(session_id, {}))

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
                await self._pubsub_obj.unsubscribe(_PROCTOR_BUS_CHANNEL)
            with contextlib.suppress(Exception):
                await self._pubsub_obj.aclose()
            self._pubsub_obj = None
        if self._pubsub_client is not None:
            with contextlib.suppress(Exception):
                await self._pubsub_client.aclose()
            self._pubsub_client = None


exam_proctor_relay = ExamProctorRelayManager()
