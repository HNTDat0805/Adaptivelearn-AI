"""Redis Pub/Sub broker for cross-worker WebSocket fan-out with echo suppression.

Uses a dedicated async Redis connection separate from the API command pool so
long-lived PSUBSCRIBE listeners can never exhaust request-path connections.
Pub/Sub is strictly ephemeral delivery (non-durable): durable state (chat,
signals, alerts) must always be persisted to PostgreSQL before publishing.
"""

from __future__ import annotations

import asyncio
import fnmatch
import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from redis.asyncio import Redis
from redis.exceptions import RedisError

from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.redis import (
    RedisService,
    classify_redis_error,
    get_redis_service,
)

logger = logging.getLogger(__name__)

PatternHandler = Callable[[str, dict[str, Any]], Awaitable[None]]


class PubSubBroker(Protocol):
    """Protocol implemented by RedisPubSubBroker and test doubles."""

    instance_id: str

    def register_pattern_handler(self, pattern: str, handler: PatternHandler) -> None:
        """Register an async callback invoked for channels matching `pattern`."""
        ...

    async def publish(self, channel: str, payload: dict[str, Any]) -> bool:
        """Publish an event envelope to `channel` for other worker instances."""
        ...


class RedisPubSubBroker:
    """Dedicated-connection Redis PSUBSCRIBE broker with backoff reconnect."""

    def __init__(
        self,
        *,
        instance_id: str | None = None,
        redis_svc_factory: Callable[[], RedisService] | None = None,
        redis_client_factory: Callable[[Settings], Redis] | None = None,
    ) -> None:
        self.instance_id: str = instance_id or uuid.uuid4().hex
        self._handlers: dict[str, list[PatternHandler]] = {}
        self._redis_svc_factory = redis_svc_factory
        self._redis_client_factory = redis_client_factory
        self._sub_client: Redis | None = None
        self._active_redis_svc: RedisService | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None
        self._enabled: bool = False

    @property
    def active_redis_service(self) -> RedisService | None:
        """Return the active RedisService only when the broker is running."""
        return self._active_redis_svc if self._enabled else None

    def register_pattern_handler(self, pattern: str, handler: PatternHandler) -> None:
        """Register a handler for a Redis glob channel pattern."""
        handlers = self._handlers.setdefault(pattern, [])
        if handler not in handlers:
            handlers.append(handler)

    def _resolve_redis_svc(self) -> RedisService | None:
        if self._redis_svc_factory is not None:
            return self._redis_svc_factory()
        try:
            return get_redis_service(get_settings())
        except Exception as exc:
            logger.debug("pubsub_redis_svc_unavailable: %s", exc)
            return None

    async def start(self, settings: Settings | None = None) -> None:
        """Start background PSUBSCRIBE listener loop if enabled."""
        cfg = settings or get_settings()
        if (
            not cfg.REDIS_PUBSUB_ENABLED
            or cfg.APP_ENV == "test"
            or cfg.is_vercel_serverless
        ):
            self._enabled = False
            self._active_redis_svc = None
            return
        if self._task is not None and not self._task.done():
            return

        self._enabled = True
        self._active_redis_svc = (
            self._redis_svc_factory()
            if self._redis_svc_factory is not None
            else get_redis_service(cfg)
        )
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(
            self._listen_loop(cfg),
            name=f"redis-pubsub-{self.instance_id[:8]}",
        )
        logger.info(
            "redis_pubsub_broker_started instance_id=%s patterns=%s",
            self.instance_id,
            sorted(self._handlers.keys()),
        )

    async def stop(self) -> None:
        """Stop background listener and close dedicated Pub/Sub Redis socket."""
        self._enabled = False
        self._active_redis_svc = None
        if self._stop_event is not None:
            self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.debug("redis_pubsub_stop_error: %s", exc)
            self._task = None
        await self._close_sub_client()
        logger.info("redis_pubsub_broker_stopped instance_id=%s", self.instance_id)

    async def _close_sub_client(self) -> None:
        if self._sub_client is not None:
            try:
                await self._sub_client.aclose()
            except Exception as exc:
                logger.debug("redis_pubsub_client_close_error: %s", exc)
            self._sub_client = None

    def _create_sub_client(self, cfg: Settings) -> Redis:
        if self._redis_client_factory is not None:
            return self._redis_client_factory(cfg)
        return Redis.from_url(
            cfg.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=cfg.REDIS_SOCKET_CONNECT_TIMEOUT,
            socket_timeout=None,
        )

    async def _dispatch_raw_message(self, channel: str, raw_data: Any) -> None:
        """Decode envelope, suppress self-origin echoes, and invoke handlers."""
        if not isinstance(raw_data, str):
            try:
                raw_data = str(raw_data)
            except Exception:
                return
        try:
            envelope = json.loads(raw_data)
        except ValueError:
            return
        if not isinstance(envelope, dict):
            return
        if envelope.get("origin") == self.instance_id:
            return
        payload = envelope.get("payload")
        if not isinstance(payload, dict):
            return

        targets: list[PatternHandler] = []
        for pattern, callbacks in list(self._handlers.items()):
            if fnmatch.fnmatchcase(channel, pattern):
                targets.extend(callbacks)

        for callback in targets:
            try:
                await callback(channel, payload)
            except Exception as exc:
                logger.warning(
                    "redis_pubsub_handler_error channel=%s error=%s",
                    channel,
                    exc,
                )

    async def _listen_loop(self, cfg: Settings) -> None:
        """Maintain persistent PSUBSCRIBE with exponential backoff reconnect."""
        backoff = max(0.05, float(cfg.REDIS_PUBSUB_RECONNECT_BASE_SECONDS))
        max_backoff = max(backoff, float(cfg.REDIS_PUBSUB_RECONNECT_MAX_SECONDS))
        stop_event = self._stop_event

        while self._enabled and (stop_event is None or not stop_event.is_set()):
            patterns = list(self._handlers.keys())
            if not patterns:
                await asyncio.sleep(0.5)
                continue

            pubsub: Any = None
            try:
                self._sub_client = self._create_sub_client(cfg)
                pubsub = self._sub_client.pubsub(ignore_subscribe_messages=True)
                await pubsub.psubscribe(*patterns)
                backoff = max(0.05, float(cfg.REDIS_PUBSUB_RECONNECT_BASE_SECONDS))
                logger.info(
                    "redis_pubsub_subscribed instance_id=%s patterns=%s",
                    self.instance_id,
                    patterns,
                )

                while self._enabled and (stop_event is None or not stop_event.is_set()):
                    msg = await pubsub.get_message(
                        ignore_subscribe_messages=True,
                        timeout=1.0,
                    )
                    if msg is None:
                        continue
                    msg_type = str(msg.get("type") or "")
                    if msg_type not in ("message", "pmessage"):
                        continue
                    channel = str(msg.get("channel") or "")
                    await self._dispatch_raw_message(channel, msg.get("data"))
            except asyncio.CancelledError:
                raise
            except (RedisError, TimeoutError, OSError) as exc:
                cat = classify_redis_error(exc)
                logger.warning(
                    "redis_pubsub_disconnected (%s) retry_in=%.2fs: %s",
                    cat.value,
                    backoff,
                    exc,
                )
            except Exception as exc:
                logger.warning(
                    "redis_pubsub_unexpected_error retry_in=%.2fs: %s",
                    backoff,
                    exc,
                )
            finally:
                if pubsub is not None:
                    try:
                        await pubsub.aclose()
                    except Exception:
                        pass
                await self._close_sub_client()

            if not self._enabled or (stop_event is not None and stop_event.is_set()):
                break
            try:
                if stop_event is not None:
                    await asyncio.wait_for(stop_event.wait(), timeout=backoff)
                else:
                    await asyncio.sleep(backoff)
            except TimeoutError:
                pass
            backoff = min(max_backoff, backoff * 2.0)

    async def publish(self, channel: str, payload: dict[str, Any]) -> bool:
        """Publish an envelope tagged with `instance_id` for cross-worker fan-out."""
        if not self._enabled:
            return False
        redis_svc = self._active_redis_svc or self._resolve_redis_svc()
        if redis_svc is None:
            return False
        envelope = json.dumps(
            {
                "origin": self.instance_id,
                "payload": payload,
            }
        )
        try:
            await redis_svc.publish(channel, envelope, raise_on_error=False)
            return True
        except Exception as exc:
            logger.warning(
                "redis_pubsub_publish_failed channel=%s error=%s",
                channel,
                exc,
            )
            return False


class InMemoryPubSubBus:
    """In-process Pub/Sub bus connecting multiple simulated worker brokers."""

    def __init__(self) -> None:
        self._brokers: list[InMemoryPubSubBroker] = []
        self.offline: bool = False

    def create_broker(self, *, instance_id: str | None = None) -> InMemoryPubSubBroker:
        broker = InMemoryPubSubBroker(bus=self, instance_id=instance_id)
        self._brokers.append(broker)
        return broker

    async def deliver(self, channel: str, raw_envelope: str) -> None:
        if self.offline:
            raise RedisError("Simulated Redis Pub/Sub outage")
        for broker in list(self._brokers):
            await broker.receive(channel, raw_envelope)


class InMemoryPubSubBroker:
    """Deterministic Pub/Sub broker double for multi-worker unit tests."""

    def __init__(
        self,
        *,
        bus: InMemoryPubSubBus,
        instance_id: str | None = None,
    ) -> None:
        self._bus = bus
        self.instance_id: str = instance_id or uuid.uuid4().hex
        self._handlers: dict[str, list[PatternHandler]] = {}

    def register_pattern_handler(self, pattern: str, handler: PatternHandler) -> None:
        handlers = self._handlers.setdefault(pattern, [])
        if handler not in handlers:
            handlers.append(handler)

    async def publish(self, channel: str, payload: dict[str, Any]) -> bool:
        envelope = json.dumps(
            {
                "origin": self.instance_id,
                "payload": payload,
            }
        )
        try:
            await self._bus.deliver(channel, envelope)
            return True
        except RedisError:
            return False

    async def receive(self, channel: str, raw_envelope: str) -> None:
        envelope = json.loads(raw_envelope)
        if envelope.get("origin") == self.instance_id:
            return
        payload = envelope.get("payload")
        if not isinstance(payload, dict):
            return
        for pattern, callbacks in list(self._handlers.items()):
            if fnmatch.fnmatchcase(channel, pattern):
                for callback in callbacks:
                    await callback(channel, payload)


redis_pubsub_broker = RedisPubSubBroker()
