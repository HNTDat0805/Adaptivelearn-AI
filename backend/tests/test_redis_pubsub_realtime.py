"""Tests for P2 Redis Pub/Sub cross-worker realtime, TTL presence, cache, and CB."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from redis.exceptions import RedisError

from backend.app.core.config import Settings
from backend.app.infrastructure.redis import InMemoryRedisClient, RedisService
from backend.app.infrastructure.redis_pubsub import (
    InMemoryPubSubBus,
    RedisPubSubBroker,
)
from backend.app.schemas.monitoring import MonitoringConfigurationUpdate
from backend.app.services.classroom_realtime import ClassroomRealtimeManager
from backend.app.services.exam_proctor_relay import ExamProctorRelayManager
from backend.app.services.monitoring.gemini_client import GeminiCircuitBreaker
from backend.app.services.monitoring.service import MonitoringService
from backend.app.services.teacher_realtime import TeacherRealtimeManager


class _FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.sent.append(payload)


@pytest.mark.asyncio
async def test_classroom_realtime_cross_worker_and_presence_ttl() -> None:
    """Two worker managers exchange broadcasts & SDP signaling without echo."""
    bus = InMemoryPubSubBus()
    redis_client = InMemoryRedisClient()
    redis_svc = RedisService(client=redis_client)

    broker_a = bus.create_broker(instance_id="worker-a")
    broker_b = bus.create_broker(instance_id="worker-b")
    mgr_a = ClassroomRealtimeManager(
        broker=broker_a,
        redis_svc_factory=lambda: redis_svc,
        presence_ttl_seconds=60,
    )
    mgr_b = ClassroomRealtimeManager(
        broker=broker_b,
        redis_svc_factory=lambda: redis_svc,
        presence_ttl_seconds=60,
    )

    session_id = uuid.uuid4()
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    ws_a = _FakeWebSocket()
    ws_b = _FakeWebSocket()

    peers_a = await mgr_a.connect(session_id, user_a, ws_a)  # type: ignore[arg-type]
    assert peers_a == []
    peers_b = await mgr_b.connect(session_id, user_b, ws_b)  # type: ignore[arg-type]
    assert user_a in peers_b

    # Broadcast from worker A reaches worker B and echoes at most once locally
    await mgr_a.broadcast_to_room(session_id, {"event": "chat_message", "text": "hi"})
    assert len(ws_a.sent) == 1
    assert len(ws_b.sent) == 1
    assert ws_b.sent[0]["text"] == "hi"

    # Targeted WebRTC signaling from worker A to user B on worker B
    delivered = await mgr_a.send_to_user(
        session_id,
        user_b,
        {"event": "webrtc_offer", "sdp": "v=0"},
    )
    assert delivered is True
    assert len(ws_b.sent) == 2
    assert ws_b.sent[1]["event"] == "webrtc_offer"

    # User A connects on worker B too; disconnecting on worker A is NOT fully offline
    ws_a_tab2 = _FakeWebSocket()
    await mgr_b.connect(session_id, user_a, ws_a_tab2)  # type: ignore[arg-type]
    became_empty = await mgr_a.disconnect(session_id, user_a, ws_a)  # type: ignore[arg-type]
    assert became_empty is False
    assert await mgr_a.disconnect(session_id, user_a, ws_a) is False  # type: ignore[arg-type]
    became_empty_last = await mgr_b.disconnect(session_id, user_a, ws_a_tab2)  # type: ignore[arg-type]
    assert became_empty_last is True

    # Outage fallback: local delivery still works when Pub/Sub bus fails
    bus.offline = True
    ws_b.sent.clear()
    await mgr_b.broadcast_to_room(session_id, {"event": "local_only"})
    assert len(ws_b.sent) == 1


@pytest.mark.asyncio
async def test_teacher_realtime_cross_worker_no_echo() -> None:
    """Teacher alerts fan out across workers with self-echo suppression."""
    bus = InMemoryPubSubBus()
    mgr_a = TeacherRealtimeManager(broker=bus.create_broker(instance_id="w1"))
    mgr_b = TeacherRealtimeManager(broker=bus.create_broker(instance_id="w2"))
    class_id = uuid.uuid4()
    ws_a = _FakeWebSocket()
    ws_b = _FakeWebSocket()

    await mgr_a.connect(class_id, ws_a)  # type: ignore[arg-type]
    await mgr_b.connect(class_id, ws_b)  # type: ignore[arg-type]

    await mgr_a.broadcast_to_class(class_id, {"event": "teacher_alert", "id": "1"})
    assert len(ws_a.sent) == 1
    assert len(ws_b.sent) == 1
    assert ws_b.sent[0]["id"] == "1"


@pytest.mark.asyncio
async def test_exam_proctor_relay_cross_worker_presence_and_frames() -> None:
    """Student on worker A and teacher inspector on worker B share frames/presence."""
    bus = InMemoryPubSubBus()
    redis_client = InMemoryRedisClient()
    redis_svc = RedisService(client=redis_client)

    relay_a = ExamProctorRelayManager(
        broker=bus.create_broker(instance_id="w1"),
        redis_svc_factory=lambda: redis_svc,
        presence_ttl_seconds=60,
    )
    relay_b = ExamProctorRelayManager(
        broker=bus.create_broker(instance_id="w2"),
        redis_svc_factory=lambda: redis_svc,
        presence_ttl_seconds=60,
    )
    session_id = uuid.uuid4()
    ws_student = _FakeWebSocket()
    ws_teacher = _FakeWebSocket()

    await relay_a.connect_student(session_id, ws_student)  # type: ignore[arg-type]
    assert await relay_b.is_student_online_async(session_id) is True

    student_online = await relay_b.connect_watcher(session_id, ws_teacher)  # type: ignore[arg-type]
    assert student_online is True
    assert await relay_a.get_watcher_count_async(session_id) == 1
    assert any(m.get("type") == "proctor_watch_state" for m in ws_student.sent)

    forwarded = await relay_a.forward_frame_to_watchers(
        session_id,
        {"type": "live_frame", "frame_data_url": "data:image/jpeg;base64,AA"},
    )
    assert forwarded >= 1
    assert any(m.get("type") == "live_frame" for m in ws_teacher.sent)

    await relay_b.disconnect_watcher(session_id, ws_teacher)  # type: ignore[arg-type]
    assert await relay_a.get_watcher_count_async(session_id) == 0


@pytest.mark.asyncio
async def test_redis_pubsub_broker_reconnect_and_echo_suppression() -> None:
    """Broker reconnects after Redis error and ignores self-origin messages."""
    attempts = 0
    received: list[tuple[str, dict[str, Any]]] = []
    ready = asyncio.Event()

    class _FakePubSub:
        def __init__(self, fail: bool) -> None:
            self._fail = fail
            self._sent = False

        async def psubscribe(self, *_patterns: str) -> None:
            if self._fail:
                raise RedisError("transient connection lost")

        async def get_message(
            self,
            *,
            ignore_subscribe_messages: bool = True,  # noqa: ARG002
            timeout: float = 1.0,  # noqa: ARG002
        ) -> dict[str, Any] | None:
            if self._sent:
                await asyncio.sleep(0.02)
                return None
            self._sent = True
            return {
                "type": "pmessage",
                "channel": "rt:teacher:class:abc",
                "data": json.dumps(
                    {"origin": "other-worker", "payload": {"msg": "ok"}}
                ),
            }

        async def aclose(self) -> None:
            return None

    class _FakeRedis:
        def __init__(self, fail: bool) -> None:
            self._fail = fail

        def pubsub(self, *, ignore_subscribe_messages: bool = True) -> _FakePubSub:  # noqa: ARG002
            return _FakePubSub(self._fail)

        async def aclose(self) -> None:
            return None

    def _client_factory(_cfg: Settings) -> Any:
        nonlocal attempts
        attempts += 1
        return _FakeRedis(fail=(attempts == 1))

    broker = RedisPubSubBroker(
        instance_id="self-worker",
        redis_client_factory=_client_factory,
    )

    async def _handler(channel: str, payload: dict[str, Any]) -> None:
        received.append((channel, payload))
        ready.set()

    broker.register_pattern_handler("rt:teacher:*", _handler)
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="local",
        REDIS_PUBSUB_ENABLED=True,
        REDIS_PUBSUB_RECONNECT_BASE_SECONDS=0.05,
        REDIS_PUBSUB_RECONNECT_MAX_SECONDS=0.2,
    )

    await broker.start(cfg)
    try:
        await asyncio.wait_for(ready.wait(), timeout=2.0)
        # Self-origin message must be suppressed
        await broker._dispatch_raw_message(
            "rt:teacher:class:abc",
            json.dumps({"origin": "self-worker", "payload": {"msg": "echo"}}),
        )
    finally:
        await broker.stop()

    assert attempts >= 2
    assert received == [("rt:teacher:class:abc", {"msg": "ok"})]


@pytest.mark.asyncio
async def test_monitoring_config_cache_hit_invalidation_and_outage() -> None:
    """Config reads hit Redis cache, invalidate on update, and fallback on error."""
    redis_client = InMemoryRedisClient()
    redis_svc = RedisService(client=redis_client)
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        MONITORING_CONFIG_CACHE_TTL_SECONDS=60,
    )

    svc = MonitoringService(
        session=MagicMock(),
        settings=settings,
        redis_svc=redis_svc,
    )
    now = datetime.now(UTC)
    db_row = SimpleNamespace(
        id=uuid.uuid4(),
        scope_type="GLOBAL",
        class_id=None,
        mediapipe_enabled=True,
        processing_fps=2.0,
        face_absence_threshold_seconds=7.0,
        off_screen_gaze_threshold_seconds=9.0,
        head_yaw_threshold_degrees=20.0,
        head_pitch_threshold_degrees=18.0,
        confidence_threshold=0.6,
        gemini_analysis_enabled=False,
        gemini_analysis_interval_seconds=60.0,
        retention_days=90,
        created_at=now,
        updated_at=now,
    )
    get_layers = AsyncMock(return_value=(None, db_row))
    svc._repo.get_configuration_layers = get_layers  # type: ignore[method-assign]
    svc._repo.upsert_configuration = AsyncMock(return_value=db_row)  # type: ignore[method-assign]
    svc._record_audit = AsyncMock()  # type: ignore[method-assign]

    cfg1, _, _ = await svc.get_effective_config_with_provenance()
    cfg2, _, _ = await svc.get_effective_config_with_provenance()
    assert cfg1.face_absence_threshold_seconds == 7.0
    assert cfg2.face_absence_threshold_seconds == 7.0
    assert get_layers.await_count == 1

    # GLOBAL update bumps version -> next read misses cache and reloads DB
    await svc.update_config(
        MonitoringConfigurationUpdate(face_absence_threshold_seconds=11.0),
        actor_user_id=uuid.uuid4(),
    )
    await svc.get_effective_config_with_provenance()
    assert get_layers.await_count == 2

    # Redis outage falls back to DB cleanly without raising
    broken_client = MagicMock()
    broken_client.get = AsyncMock(side_effect=RedisError("down"))
    broken_client.set = AsyncMock(side_effect=RedisError("down"))
    broken_redis = RedisService(client=broken_client)
    svc_degraded = MonitoringService(
        session=MagicMock(),
        settings=settings,
        redis_svc=broken_redis,
    )
    svc_degraded._repo.get_configuration_layers = AsyncMock(  # type: ignore[method-assign]
        return_value=(None, db_row)
    )
    cfg_fallback, _, _ = await svc_degraded.get_effective_config_with_provenance()
    assert cfg_fallback.face_absence_threshold_seconds == 7.0


@pytest.mark.asyncio
async def test_gemini_circuit_breaker_syncs_across_workers_via_redis() -> None:
    """Trips on worker A open worker B's circuit; success resets both."""
    shared_redis = RedisService(client=InMemoryRedisClient())
    cb_a = GeminiCircuitBreaker(
        failure_threshold=2, cooldown_seconds=30.0, redis_svc=shared_redis
    )
    cb_b = GeminiCircuitBreaker(
        failure_threshold=2, cooldown_seconds=30.0, redis_svc=shared_redis
    )

    assert await cb_b.is_open_async() is False
    await cb_a.record_failure_async()
    assert await cb_b.is_open_async() is False
    await cb_a.record_failure_async()
    assert await cb_a.is_open_async() is True
    assert await cb_b.is_open_async() is True

    await cb_b.record_success_async()
    assert await cb_a.is_open_async() is False
    assert await cb_b.is_open_async() is False
