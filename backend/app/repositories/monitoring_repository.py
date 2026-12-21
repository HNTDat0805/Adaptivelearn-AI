"""Async SQLAlchemy 2.0 repository for Phase 9 AI Observational Monitoring domain."""

import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import String, and_, bindparam, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import ARRAY as PG_ARRAY
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload, selectinload

from backend.app.models.assessment import Assessment, AssessmentAttempt
from backend.app.models.auth import User
from backend.app.models.classroom import ClassroomSession
from backend.app.models.monitoring import (
    GeminiAnalysis,
    MonitoringAggregate,
    MonitoringAuditLog,
    MonitoringConfiguration,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
)


class MonitoringRepository:
    """Encapsulates async persistence queries and mutations for monitoring
    sessions, signals, aggregates, Gemini analyses, configs, and audit logs.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ==========================================================================
    # MONITORING SESSION OPERATIONS
    # ==========================================================================

    async def create_session(
        self, monitoring_session: MonitoringSession
    ) -> MonitoringSession:
        """Persist a new monitoring session."""
        self._session.add(monitoring_session)
        await self._session.commit()
        await self._session.refresh(monitoring_session)
        return monitoring_session

    async def acquire_session_ingest_lock(self, session_id: uuid.UUID) -> None:
        """Acquire a database-level per-session serialization lock BEFORE reading
        temporal observation history so concurrent transactions across workers
        serialize on the same session_id without blocking other sessions.
        """
        if self._session.in_transaction():
            # Close any prior read-only snapshot (e.g., get_current_user) before
            # taking the WAL/MVCC write lock so SELECTs see latest committed state.
            if (
                not self._session.new
                and not self._session.dirty
                and not self._session.deleted
            ):
                await self._session.commit()

        bind = self._session.get_bind()
        dialect_name = bind.dialect.name if bind is not None else ""
        if dialect_name == "sqlite":
            # In SQLite WAL mode, a write statement as the first statement of
            # a transaction acquires WAL_WRITE_LOCK before pinning read snapshot.
            await self._session.execute(
                update(MonitoringSession)
                .where(MonitoringSession.id == session_id)
                .values(updated_at=MonitoringSession.updated_at)
            )
        elif dialect_name == "postgresql":
            await self._session.execute(
                select(MonitoringSession.id)
                .where(MonitoringSession.id == session_id)
                .with_for_update()
            )

    async def acquire_session_for_ingest(
        self, session_id: uuid.UUID
    ) -> MonitoringSession | None:
        """Acquire per-session lock and load MonitoringSession in one path.

        On PostgreSQL, acquires FOR UPDATE directly inside the session load query
        (single round-trip instead of separate SELECT id FOR UPDATE + SELECT *).
        On SQLite WAL, acquires write lock before pinning read snapshot.
        """
        if (
            self._session.in_transaction()
            and not self._session.new
            and not self._session.dirty
            and not self._session.deleted
        ):
            await self._session.commit()

        bind = self._session.get_bind()
        dialect_name = bind.dialect.name if bind is not None else ""
        if dialect_name == "sqlite":
            await self._session.execute(
                update(MonitoringSession)
                .where(MonitoringSession.id == session_id)
                .values(updated_at=MonitoringSession.updated_at)
            )
            return await self.get_session_for_ingest(session_id, for_update=False)
        return await self.get_session_for_ingest(
            session_id, for_update=(dialect_name == "postgresql")
        )

    async def get_session_access_meta(
        self, session_id: uuid.UUID
    ) -> tuple[uuid.UUID, datetime] | None:
        """Fetch (student_id, started_at) columns without identity-map loading."""
        stmt = select(MonitoringSession.student_id, MonitoringSession.started_at).where(
            MonitoringSession.id == session_id
        )
        row = (await self._session.execute(stmt)).first()
        if row is None:
            return None
        return (cast(uuid.UUID, row[0]), cast(datetime, row[1]))

    async def get_ws_handshake_state(
        self, session_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[uuid.UUID | None, uuid.UUID | None, str | None]:
        """Fetch active user ID, session owner ID, and status in one round-trip."""
        stmt = select(
            select(User.id)
            .where(User.id == user_id, User.is_active.is_(True))
            .limit(1)
            .scalar_subquery(),
            select(MonitoringSession.student_id)
            .where(MonitoringSession.id == session_id)
            .limit(1)
            .scalar_subquery(),
            select(MonitoringSession.status)
            .where(MonitoringSession.id == session_id)
            .limit(1)
            .scalar_subquery(),
        )
        row = (await self._session.execute(stmt)).one()
        return (row[0], row[1], row[2])

    async def get_session_for_ingest(
        self, session_id: uuid.UUID, *, for_update: bool = False
    ) -> MonitoringSession | None:
        """Fast single-query session lookup for high-frequency telemetry ingestion
        without eager-loading unrelated attempt/course/student relationships.
        """
        stmt = (
            select(MonitoringSession)
            .where(MonitoringSession.id == session_id)
            .options(
                noload(MonitoringSession.attempt),
                noload(MonitoringSession.classroom_session),
                noload(MonitoringSession.student),
                noload(MonitoringSession.signals),
                noload(MonitoringSession.aggregates),
                noload(MonitoringSession.gemini_analyses),
            )
        )
        if for_update:
            bind = self._session.get_bind()
            if bind is not None and bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update()
        return cast(MonitoringSession | None, await self._session.scalar(stmt))

    async def get_session_by_id(
        self, session_id: uuid.UUID, *, load_signals: bool = False
    ) -> MonitoringSession | None:
        """Retrieve monitoring session by ID with eager loading."""
        stmt = (
            select(MonitoringSession)
            .where(MonitoringSession.id == session_id)
            .options(
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.course),
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.class_),
                selectinload(MonitoringSession.classroom_session).selectinload(
                    ClassroomSession.class_
                ),
                selectinload(MonitoringSession.student),
                noload(MonitoringSession.aggregates),
                noload(MonitoringSession.gemini_analyses),
            )
        )
        if load_signals:
            stmt = stmt.options(selectinload(MonitoringSession.signals))
        else:
            stmt = stmt.options(noload(MonitoringSession.signals))

        return cast(MonitoringSession | None, await self._session.scalar(stmt))

    async def get_active_session_by_attempt(
        self, attempt_id: uuid.UUID
    ) -> MonitoringSession | None:
        """Retrieve currently active monitoring session for an attempt."""
        stmt = (
            select(MonitoringSession)
            .where(
                MonitoringSession.attempt_id == attempt_id,
                MonitoringSession.status.in_(
                    [
                        MonitoringSessionStatus.ACTIVE.value,
                        MonitoringSessionStatus.PAUSED.value,
                    ]
                ),
            )
            .options(
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.course),
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.class_),
                selectinload(MonitoringSession.classroom_session).selectinload(
                    ClassroomSession.class_
                ),
                selectinload(MonitoringSession.student),
                noload(MonitoringSession.signals),
                noload(MonitoringSession.aggregates),
                noload(MonitoringSession.gemini_analyses),
            )
            .order_by(MonitoringSession.started_at.desc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def list_sessions_by_attempt(
        self, attempt_id: uuid.UUID
    ) -> Sequence[MonitoringSession]:
        """List all monitoring sessions for a given assessment attempt."""
        stmt = (
            select(MonitoringSession)
            .where(MonitoringSession.attempt_id == attempt_id)
            .options(
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.course),
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.class_),
                selectinload(MonitoringSession.classroom_session).selectinload(
                    ClassroomSession.class_
                ),
                selectinload(MonitoringSession.student),
            )
            .order_by(MonitoringSession.started_at.asc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def get_active_session_by_classroom_student(
        self,
        classroom_session_id: uuid.UUID,
        student_id: uuid.UUID,
    ) -> MonitoringSession | None:
        """Retrieve active or paused monitoring session for a classroom student."""
        stmt = (
            select(MonitoringSession)
            .where(
                MonitoringSession.classroom_session_id == classroom_session_id,
                MonitoringSession.student_id == student_id,
                MonitoringSession.status.in_(
                    [
                        MonitoringSessionStatus.ACTIVE.value,
                        MonitoringSessionStatus.PAUSED.value,
                    ]
                ),
            )
            .options(
                selectinload(MonitoringSession.classroom_session).selectinload(
                    ClassroomSession.class_
                ),
                selectinload(MonitoringSession.student),
                noload(MonitoringSession.signals),
                noload(MonitoringSession.aggregates),
                noload(MonitoringSession.gemini_analyses),
            )
            .order_by(MonitoringSession.started_at.desc())
            .limit(1)
        )
        return cast(MonitoringSession | None, await self._session.scalar(stmt))

    async def list_sessions_by_classroom(
        self,
        classroom_session_id: uuid.UUID,
        *,
        active_only: bool = False,
    ) -> list[MonitoringSession]:
        """List monitoring sessions linked to a classroom session."""
        conditions = [MonitoringSession.classroom_session_id == classroom_session_id]
        if active_only:
            conditions.append(
                MonitoringSession.status.in_(
                    [
                        MonitoringSessionStatus.ACTIVE.value,
                        MonitoringSessionStatus.PAUSED.value,
                    ]
                )
            )
        stmt = (
            select(MonitoringSession)
            .where(*conditions)
            .options(
                selectinload(MonitoringSession.student),
                selectinload(MonitoringSession.aggregates),
                noload(MonitoringSession.signals),
                noload(MonitoringSession.gemini_analyses),
            )
            .order_by(MonitoringSession.started_at.desc())
        )
        return list((await self._session.scalars(stmt)).all())

    async def get_classroom_context_for_ingest(
        self,
        classroom_session_id: uuid.UUID,
        student_id: uuid.UUID,
    ) -> tuple[ClassroomSession | None, User | None]:
        """Fetch classroom session (with class) and student user cleanly."""
        cs_stmt = (
            select(ClassroomSession)
            .where(ClassroomSession.id == classroom_session_id)
            .options(selectinload(ClassroomSession.class_))
        )
        cs = await self._session.scalar(cs_stmt)
        student = await self._session.scalar(
            select(User).options(selectinload(User.roles)).where(User.id == student_id)
        )
        return cs, student

    async def count_signals_for_classroom(
        self,
        classroom_session_id: uuid.UUID,
    ) -> int:
        """Count persisted telemetry signals across all sessions in a classroom."""
        stmt = (
            select(func.count(ObservationSignal.id))
            .join(
                MonitoringSession,
                ObservationSignal.session_id == MonitoringSession.id,
            )
            .where(MonitoringSession.classroom_session_id == classroom_session_id)
        )
        return int(await self._session.scalar(stmt) or 0)

    async def list_sessions_by_student(
        self, student_id: uuid.UUID
    ) -> Sequence[MonitoringSession]:
        """List all monitoring sessions belonging to a student."""
        stmt = (
            select(MonitoringSession)
            .where(MonitoringSession.student_id == student_id)
            .options(
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.course),
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.class_),
                selectinload(MonitoringSession.classroom_session).selectinload(
                    ClassroomSession.class_
                ),
                selectinload(MonitoringSession.student),
            )
            .order_by(MonitoringSession.started_at.desc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def update_session(
        self, monitoring_session: MonitoringSession
    ) -> MonitoringSession:
        """Commit mutations made to a monitoring session entity."""
        await self._session.commit()
        await self._session.refresh(monitoring_session)
        return monitoring_session

    async def purge_expired_sessions(self, cutoff_now: datetime) -> int:
        """Delete non-active sessions whose retention deadline has passed."""
        stmt = select(MonitoringSession).where(
            MonitoringSession.retention_expires_at.is_not(None),
            MonitoringSession.retention_expires_at <= cutoff_now,
            MonitoringSession.status != MonitoringSessionStatus.ACTIVE.value,
        )
        expired = list((await self._session.scalars(stmt)).all())
        for session_obj in expired:
            await self._session.delete(session_obj)
        if expired:
            await self._session.commit()
        return len(expired)

    # ==========================================================================
    # OBSERVATION SIGNAL OPERATIONS
    # ==========================================================================

    async def get_existing_client_event_ids(
        self,
        session_id: uuid.UUID,
        client_event_ids: Sequence[str],
    ) -> set[str]:
        """Return subset of client_event_ids already persisted for session_id."""
        if not client_event_ids:
            return set()
        stmt = select(ObservationSignal.client_event_id).where(
            ObservationSignal.session_id == session_id,
            ObservationSignal.client_event_id.in_(list(client_event_ids)),
        )
        rows = (await self._session.scalars(stmt)).all()
        return {str(r) for r in rows if r is not None}

    async def save_signals(
        self, signals: list[ObservationSignal]
    ) -> list[ObservationSignal]:
        """Batch persist telemetry observation signals."""
        if not signals:
            return []

        self._session.add_all(signals)
        await self._session.commit()
        for sig in signals:
            self._session.expunge(sig)
        return signals

    async def acquire_ingestion_locks(
        self,
        *,
        session_id: uuid.UUID,
        coalescing_keys: Sequence[tuple[uuid.UUID, uuid.UUID, str]] = (),
    ) -> None:
        """Serialize concurrent writes for a session and alert coalescing keys.

        On PostgreSQL, acquires FOR UPDATE on the pre-existing monitoring_session row
        plus deterministic transaction-scoped advisory locks ordered by coalescing key
        so parallel workers cannot race when creating the first alert row.
        """
        bind = self._session.get_bind()
        dialect_name = bind.dialect.name if bind is not None else ""
        if dialect_name != "postgresql":
            return

        await self._session.execute(
            text("SELECT id FROM monitoring_sessions WHERE id = :sid FOR UPDATE"),
            {"sid": session_id},
        )
        unique_sorted_keys = sorted(
            {(cid, sid, cat) for cid, sid, cat in coalescing_keys},
            key=lambda item: (str(item[0]), str(item[1]), item[2]),
        )
        if unique_sorted_keys:
            lock_keys = [
                f"alert:{cid}:{sid}:{cat}" for cid, sid, cat in unique_sorted_keys
            ]
            stmt = text(
                "SELECT pg_advisory_xact_lock(hashtext(k)) "
                "FROM unnest(CAST(:lock_keys AS text[])) "
                "WITH ORDINALITY AS t(k, ord) "
                "ORDER BY ord"
            ).bindparams(bindparam("lock_keys", type_=PG_ARRAY(String)))
            await self._session.execute(stmt, {"lock_keys": lock_keys})

    async def persist_ingestion_atomic(
        self,
        *,
        session_id: uuid.UUID,
        signals: list[ObservationSignal],
        new_camera_state: str | None = None,
        new_client_metadata: dict[str, Any] | None = None,
        update_signal_metadata: Sequence[tuple[uuid.UUID, dict[str, Any]]]
        | None = None,
        commit: bool = True,
    ) -> list[ObservationSignal]:
        """Atomically persist observation/event signals with DB conflict safety
        and update monitoring_session.camera_state / client_metadata / episode states
        in the same transaction.

        Uses INSERT ... ON CONFLICT (session_id, client_event_id) DO NOTHING
        on PostgreSQL and SQLite so a duplicate event or concurrent insert from
        another worker NEVER rolls back valid new observations in the same batch.
        """
        if (
            not signals
            and new_camera_state is None
            and new_client_metadata is None
            and not update_signal_metadata
        ):
            return []

        now_utc = datetime.now(UTC)
        bind = self._session.get_bind()
        dialect_name = bind.dialect.name if bind is not None else ""

        idempotent_rows: list[ObservationSignal] = []
        unkeyed_rows: list[ObservationSignal] = []
        for sig in signals:
            if sig.id is None:
                sig.id = uuid.uuid4()
            if sig.created_at is None:
                sig.created_at = now_utc
            if sig.updated_at is None:
                sig.updated_at = now_utc
            if sig.client_event_id is not None:
                idempotent_rows.append(sig)
            else:
                unkeyed_rows.append(sig)

        saved_signals: list[ObservationSignal] = []

        if idempotent_rows:
            values = [
                {
                    "id": sig.id,
                    "session_id": sig.session_id,
                    "attempt_id": sig.attempt_id,
                    "student_id": sig.student_id,
                    "signal_type": sig.signal_type,
                    "signal_value": sig.signal_value,
                    "confidence": sig.confidence,
                    "timestamp": sig.timestamp,
                    "source": sig.source,
                    "client_event_id": sig.client_event_id,
                    "signal_metadata": sig.signal_metadata,
                    "created_at": sig.created_at,
                    "updated_at": sig.updated_at,
                }
                for sig in idempotent_rows
            ]
            if dialect_name in ("postgresql", "sqlite"):
                insert_fn = (
                    pg_insert(ObservationSignal)
                    if dialect_name == "postgresql"
                    else sqlite_insert(ObservationSignal)
                )
                stmt = (
                    insert_fn.values(values)
                    .on_conflict_do_nothing(
                        index_elements=["session_id", "client_event_id"]
                    )
                    .returning(ObservationSignal.id)
                )
                result = await self._session.execute(stmt)
                inserted_ids = {row[0] for row in result.all()}
                for sig in idempotent_rows:
                    if sig.id in inserted_ids:
                        saved_signals.append(sig)
            else:
                self._session.add_all(idempotent_rows)
                saved_signals.extend(idempotent_rows)

        if unkeyed_rows:
            self._session.add_all(unkeyed_rows)
            saved_signals.extend(unkeyed_rows)

        if update_signal_metadata:
            for sig_row_id, updated_meta in update_signal_metadata:
                await self._session.execute(
                    update(ObservationSignal)
                    .where(ObservationSignal.id == sig_row_id)
                    .values(signal_metadata=updated_meta, updated_at=now_utc)
                )

        if new_camera_state is not None or new_client_metadata is not None:
            session_values: dict[str, Any] = {"updated_at": now_utc}
            if new_camera_state is not None:
                session_values["camera_state"] = new_camera_state
            if new_client_metadata is not None:
                session_values["client_metadata"] = new_client_metadata
            await self._session.execute(
                update(MonitoringSession)
                .where(MonitoringSession.id == session_id)
                .values(**session_values)
            )

        if commit:
            await self._session.commit()
            self._session.expunge_all()
        else:
            await self._session.flush()
        return saved_signals

    async def list_signals_by_session(
        self,
        session_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
        signal_type: str | None = None,
    ) -> Sequence[ObservationSignal]:
        """Retrieve paginated observation signals for a monitoring session."""
        stmt = (
            select(ObservationSignal)
            .where(ObservationSignal.session_id == session_id)
            .options(
                noload(ObservationSignal.session),
                noload(ObservationSignal.attempt),
                noload(ObservationSignal.student),
            )
            .order_by(ObservationSignal.timestamp.desc())
            .limit(limit)
            .offset(offset)
        )
        if signal_type:
            stmt = stmt.where(ObservationSignal.signal_type == signal_type)

        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def list_all_signals_by_session_ordered(
        self,
        session_id: uuid.UUID,
        *,
        limit: int = 2000,
    ) -> list[ObservationSignal]:
        """Retrieve chronologically ordered signals for aggregation and AI analysis."""
        stmt = (
            select(ObservationSignal)
            .where(ObservationSignal.session_id == session_id)
            .options(
                noload(ObservationSignal.session),
                noload(ObservationSignal.attempt),
                noload(ObservationSignal.student),
            )
            .order_by(ObservationSignal.timestamp.asc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())

    async def count_signals_by_session(self, session_id: uuid.UUID) -> int:
        """Count total recorded signals for a session."""
        stmt = select(func.count(ObservationSignal.id)).where(
            ObservationSignal.session_id == session_id
        )
        count = await self._session.scalar(stmt)
        return count or 0

    async def get_session_signal_counts(self, session_id: uuid.UUID) -> dict[str, int]:
        """Return breakdown of signal counts grouped by signal_type."""
        stmt = (
            select(ObservationSignal.signal_type, func.count(ObservationSignal.id))
            .where(ObservationSignal.session_id == session_id)
            .group_by(ObservationSignal.signal_type)
        )
        result = await self._session.execute(stmt)
        return {str(row[0]): int(row[1]) for row in result.all()}

    async def get_session_temporal_anomalies(
        self, session_id: uuid.UUID
    ) -> list[ObservationSignal]:
        """Retrieve all sustained temporal anomaly events persisted for session_id."""
        stmt = (
            select(ObservationSignal)
            .where(
                ObservationSignal.session_id == session_id,
                ObservationSignal.signal_type.in_(
                    [
                        "ANOMALY_SUSTAINED_ABSENCE",
                        "ANOMALY_REPEATED_STATE",
                        "PROLONGED_EYE_CLOSURE",
                        "ANOMALY_MULTIPLE_PERSONS",
                    ]
                ),
            )
            .options(
                noload(ObservationSignal.session),
                noload(ObservationSignal.attempt),
                noload(ObservationSignal.student),
            )
            .order_by(ObservationSignal.timestamp.asc())
        )
        return list((await self._session.scalars(stmt)).all())

    async def get_temporal_raw_signals_context(
        self,
        session_id: uuid.UUID,
        *,
        batch_min_ts: datetime,
        batch_max_ts: datetime,
        max_step_seconds: float,
        min_lookback_seconds: float | None = None,
        is_break_signal_fn: Callable[[ObservationSignal], bool] | None = None,
        chunk_size: int = 100,
        max_chunks: int = 50,
    ) -> list[ObservationSignal]:
        """Load unbroken raw signal chains around [batch_min_ts, batch_max_ts]
        regardless of duration (>30s) or sample count (>40 obs), plus forward
        context for late/out-of-order packets.
        """
        raw_base_filter = (
            ObservationSignal.session_id == session_id,
            ~ObservationSignal.signal_type.like("ANOMALY_%"),
        )
        noload_opts = (
            noload(ObservationSignal.session),
            noload(ObservationSignal.attempt),
            noload(ObservationSignal.student),
        )

        # 1. Forward walk (> batch_max_ts) to capture late/out-of-order arrivals
        forward_rows: list[ObservationSignal] = []
        fwd_cursor_ts: datetime | None = None
        fwd_cursor_id: uuid.UUID | None = None
        prev_fwd_ts = batch_max_ts
        for chunk_idx in range(max_chunks):
            if chunk_idx == 0 or fwd_cursor_ts is None or fwd_cursor_id is None:
                fwd_filter = ObservationSignal.timestamp > batch_max_ts
            else:
                fwd_filter = or_(
                    ObservationSignal.timestamp > fwd_cursor_ts,
                    and_(
                        ObservationSignal.timestamp == fwd_cursor_ts,
                        ObservationSignal.id > fwd_cursor_id,
                    ),
                )
            fwd_stmt = (
                select(ObservationSignal)
                .where(*raw_base_filter, fwd_filter)
                .options(*noload_opts)
                .order_by(ObservationSignal.timestamp.asc(), ObservationSignal.id.asc())
                .limit(chunk_size)
            )
            chunk = list((await self._session.scalars(fwd_stmt)).all())
            if not chunk:
                break
            hit_boundary = False
            for row in chunk:
                meta = row.signal_metadata or {}
                if meta.get("initial_state"):
                    continue
                row_ts = (
                    row.timestamp.replace(tzinfo=UTC)
                    if row.timestamp.tzinfo is None
                    else row.timestamp.astimezone(UTC)
                )
                if (row_ts - prev_fwd_ts).total_seconds() > max_step_seconds:
                    hit_boundary = True
                    break
                forward_rows.append(row)
                prev_fwd_ts = row_ts
                if is_break_signal_fn is not None and is_break_signal_fn(row):
                    hit_boundary = True
                    break
            if hit_boundary or len(chunk) < chunk_size:
                break
            fwd_cursor_ts = chunk[-1].timestamp
            fwd_cursor_id = chunk[-1].id

        # 2. Backward walk (<= batch_max_ts) in chunks until break or disconnect gap
        # Wait to break past guaranteed lookback window (e.g. 75s for W_med=60s).
        lookback_cutoff = (
            batch_max_ts - timedelta(seconds=min_lookback_seconds)
            if min_lookback_seconds is not None
            else batch_min_ts
        )
        backward_rows: list[ObservationSignal] = []
        bwd_cursor_ts: datetime | None = None
        bwd_cursor_id: uuid.UUID | None = None
        next_bwd_ts = batch_min_ts

        for chunk_idx in range(max_chunks):
            if chunk_idx == 0 or bwd_cursor_ts is None or bwd_cursor_id is None:
                bwd_filter = ObservationSignal.timestamp <= batch_max_ts
            else:
                bwd_filter = or_(
                    ObservationSignal.timestamp < bwd_cursor_ts,
                    and_(
                        ObservationSignal.timestamp == bwd_cursor_ts,
                        ObservationSignal.id < bwd_cursor_id,
                    ),
                )
            bwd_stmt = (
                select(ObservationSignal)
                .where(*raw_base_filter, bwd_filter)
                .options(*noload_opts)
                .order_by(
                    ObservationSignal.timestamp.desc(), ObservationSignal.id.desc()
                )
                .limit(chunk_size)
            )
            chunk = list((await self._session.scalars(bwd_stmt)).all())
            if not chunk:
                break
            hit_boundary = False
            for row in chunk:
                meta = row.signal_metadata or {}
                if meta.get("initial_state"):
                    continue
                row_ts = (
                    row.timestamp.replace(tzinfo=UTC)
                    if row.timestamp.tzinfo is None
                    else row.timestamp.astimezone(UTC)
                )
                # Only stop at gap/break strictly before batch_min_ts & lookback_cutoff
                if row_ts < batch_min_ts and row_ts < lookback_cutoff:
                    if (next_bwd_ts - row_ts).total_seconds() > max_step_seconds:
                        hit_boundary = True
                        break
                    backward_rows.append(row)
                    next_bwd_ts = row_ts
                    if is_break_signal_fn is not None and is_break_signal_fn(row):
                        hit_boundary = True
                        break
                else:
                    backward_rows.append(row)
                    next_bwd_ts = min(next_bwd_ts, row_ts)
            if hit_boundary or len(chunk) < chunk_size:
                break
            bwd_cursor_ts = chunk[-1].timestamp
            bwd_cursor_id = chunk[-1].id

        backward_rows.reverse()
        return backward_rows + forward_rows

    async def list_recent_raw_signals_window(
        self,
        session_id: uuid.UUID,
        *,
        since_timestamp: datetime | None = None,
        limit: int = 200,
    ) -> list[ObservationSignal]:
        """Retrieve recent non-anomaly signals ordered chronologically for
        cross-batch temporal analysis.
        """
        stmt = (
            select(ObservationSignal)
            .where(
                ObservationSignal.session_id == session_id,
                ~ObservationSignal.signal_type.like("ANOMALY_%"),
            )
            .options(
                noload(ObservationSignal.session),
                noload(ObservationSignal.attempt),
                noload(ObservationSignal.student),
            )
        )
        if since_timestamp is not None:
            stmt = stmt.where(ObservationSignal.timestamp >= since_timestamp)
        stmt = stmt.order_by(ObservationSignal.timestamp.desc()).limit(limit)
        rows = list((await self._session.scalars(stmt)).all())
        rows.reverse()
        return rows

    async def get_session_anomalies(
        self, session_id: uuid.UUID
    ) -> Sequence[ObservationSignal]:
        """Retrieve aggregated anomaly observation signals for a session."""
        stmt = (
            select(ObservationSignal)
            .where(
                ObservationSignal.session_id == session_id,
                ObservationSignal.signal_type.like("ANOMALY_%"),
            )
            .options(
                noload(ObservationSignal.session),
                noload(ObservationSignal.attempt),
                noload(ObservationSignal.student),
            )
            .order_by(ObservationSignal.timestamp.desc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()

    # ==========================================================================
    # AGGREGATION & GEMINI ANALYSIS OPERATIONS
    # ==========================================================================

    async def save_aggregate(
        self, aggregate: MonitoringAggregate
    ) -> MonitoringAggregate:
        """Persist a computed session MonitoringAggregate snapshot."""
        self._session.add(aggregate)
        await self._session.commit()
        await self._session.refresh(aggregate)
        return aggregate

    async def get_latest_aggregate(
        self, session_id: uuid.UUID
    ) -> MonitoringAggregate | None:
        """Fetch the most recent MonitoringAggregate for session_id."""
        stmt = (
            select(MonitoringAggregate)
            .where(MonitoringAggregate.session_id == session_id)
            .order_by(MonitoringAggregate.created_at.desc())
            .limit(1)
        )
        return cast(MonitoringAggregate | None, await self._session.scalar(stmt))

    async def save_gemini_analysis(self, analysis: GeminiAnalysis) -> GeminiAnalysis:
        """Persist a GeminiAnalysis record."""
        self._session.add(analysis)
        await self._session.commit()
        await self._session.refresh(analysis)
        return analysis

    async def list_gemini_analyses(
        self, session_id: uuid.UUID, *, limit: int = 20
    ) -> list[GeminiAnalysis]:
        """List GeminiAnalysis records for a session newest-first."""
        stmt = (
            select(GeminiAnalysis)
            .where(GeminiAnalysis.session_id == session_id)
            .order_by(GeminiAnalysis.created_at.desc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())

    async def get_latest_gemini_analysis(
        self, session_id: uuid.UUID
    ) -> GeminiAnalysis | None:
        """Fetch latest GeminiAnalysis record for session_id."""
        stmt = (
            select(GeminiAnalysis)
            .where(GeminiAnalysis.session_id == session_id)
            .order_by(GeminiAnalysis.created_at.desc())
            .limit(1)
        )
        return cast(GeminiAnalysis | None, await self._session.scalar(stmt))

    # ==========================================================================
    # CONFIGURATION & AUDIT LOG OPERATIONS
    # ==========================================================================

    async def get_configuration_layers(
        self, class_id: uuid.UUID | None = None
    ) -> tuple[MonitoringConfiguration | None, MonitoringConfiguration | None]:
        """Fetch (class_config, global_config) layers for provenance resolution."""
        class_cfg: MonitoringConfiguration | None = None
        if class_id is not None:
            class_stmt = select(MonitoringConfiguration).where(
                MonitoringConfiguration.scope_type == "CLASS",
                MonitoringConfiguration.class_id == class_id,
            )
            class_cfg = await self._session.scalar(class_stmt)

        global_stmt = select(MonitoringConfiguration).where(
            MonitoringConfiguration.scope_type == "GLOBAL",
            MonitoringConfiguration.class_id.is_(None),
        )
        global_cfg = cast(
            MonitoringConfiguration | None,
            await self._session.scalar(global_stmt),
        )
        return class_cfg, global_cfg

    async def get_configuration(
        self, class_id: uuid.UUID | None = None
    ) -> MonitoringConfiguration | None:
        """Fetch MonitoringConfiguration by class_id or GLOBAL scope."""
        if class_id is not None:
            stmt = select(MonitoringConfiguration).where(
                MonitoringConfiguration.scope_type == "CLASS",
                MonitoringConfiguration.class_id == class_id,
            )
            cfg = await self._session.scalar(stmt)
            if cfg is not None:
                return cfg

        global_stmt = select(MonitoringConfiguration).where(
            MonitoringConfiguration.scope_type == "GLOBAL",
            MonitoringConfiguration.class_id.is_(None),
        )
        return cast(
            MonitoringConfiguration | None,
            await self._session.scalar(global_stmt),
        )

    async def upsert_configuration(
        self,
        *,
        scope_type: str,
        class_id: uuid.UUID | None,
        values: dict[str, Any],
        updated_by: uuid.UUID | None,
    ) -> MonitoringConfiguration:
        """Insert or update centralized monitoring threshold configuration."""
        if scope_type == "CLASS" and class_id is not None:
            stmt = select(MonitoringConfiguration).where(
                MonitoringConfiguration.scope_type == "CLASS",
                MonitoringConfiguration.class_id == class_id,
            )
        else:
            stmt = select(MonitoringConfiguration).where(
                MonitoringConfiguration.scope_type == "GLOBAL",
                MonitoringConfiguration.class_id.is_(None),
            )
        existing = await self._session.scalar(stmt)
        if existing is None:
            existing = MonitoringConfiguration(
                scope_type=scope_type,
                class_id=class_id,
                updated_by=updated_by,
                **values,
            )
            self._session.add(existing)
        else:
            for field_name, field_val in values.items():
                setattr(existing, field_name, field_val)
            existing.updated_by = updated_by
            existing.updated_at = datetime.now(UTC)
        await self._session.commit()
        await self._session.refresh(existing)
        return existing

    async def create_audit_log(self, entry: MonitoringAuditLog) -> MonitoringAuditLog:
        """Persist an immutable monitoring audit log entry."""
        self._session.add(entry)
        await self._session.commit()
        await self._session.refresh(entry)
        return entry

    async def list_audit_logs(
        self,
        *,
        session_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[MonitoringAuditLog]:
        """List audit log entries newest-first."""
        stmt = (
            select(MonitoringAuditLog)
            .order_by(MonitoringAuditLog.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        if session_id is not None:
            stmt = stmt.where(MonitoringAuditLog.session_id == session_id)
        return list((await self._session.scalars(stmt)).all())
