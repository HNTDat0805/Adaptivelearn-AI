"""Standalone verification script for live Google Gemini AI Monitoring integration.

Usage:
    GEMINI_ENABLED=true GEMINI_ANALYSIS_ENABLED=true GEMINI_API_KEY=<real-key> \
        .venv/Scripts/python.exe scripts/verify_gemini_monitoring.py
"""

import asyncio
import json
import sys
import uuid
from datetime import UTC, datetime, timedelta

from backend.app.core.config import get_settings
from backend.app.models.monitoring import (
    CameraState,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)
from backend.app.services.monitoring.aggregator import EventAggregationService
from backend.app.services.monitoring.gemini_client import GeminiMonitoringAnalyzer


async def main() -> int:
    get_settings.cache_clear()
    settings = get_settings()

    api_key = (settings.gemini_api_key_unmasked or "").strip()
    if (
        not settings.is_gemini_monitoring_enabled
        or not api_key
        or "your-gemini" in api_key.lower()
    ):
        sys.stdout.write(
            "SKIPPED: Live Gemini API verification requires setting "
            "GEMINI_ENABLED=true, GEMINI_ANALYSIS_ENABLED=true, and a valid "
            "GEMINI_API_KEY in .env or environment.\n"
        )
        return 2

    start_ts = datetime.now(UTC) - timedelta(seconds=60)
    session_id = uuid.uuid4()
    mon_session = MonitoringSession(
        id=session_id,
        attempt_id=uuid.uuid4(),
        student_id=uuid.uuid4(),
        status=MonitoringSessionStatus.STOPPED.value,
        camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        started_at=start_ts,
        stopped_at=datetime.now(UTC),
    )
    signals = [
        ObservationSignal(
            session_id=session_id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.FACE_PRESENT.value,
            confidence=0.94,
            timestamp=start_ts + timedelta(seconds=5),
            signal_metadata={"head_direction": "forward"},
        ),
        ObservationSignal(
            session_id=session_id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.NO_FACE_DETECTED.value,
            confidence=0.91,
            timestamp=start_ts + timedelta(seconds=20),
        ),
        ObservationSignal(
            session_id=session_id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.FACE_PRESENT.value,
            confidence=0.92,
            timestamp=start_ts + timedelta(seconds=26),
            signal_metadata={"head_direction": "forward"},
        ),
    ]
    aggregate = EventAggregationService(settings).build_aggregate(mon_session, signals)
    analyzer = GeminiMonitoringAnalyzer(settings)
    outcome = await analyzer.analyze_session(mon_session, aggregate, signals)

    sys.stdout.write(f"Status: {outcome.status}\n")
    sys.stdout.write(f"Model: {outcome.model_name}\n")
    sys.stdout.write(f"Latency (ms): {outcome.latency_ms}\n")
    if outcome.structured_output is not None:
        sys.stdout.write(
            json.dumps(
                outcome.structured_output.model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        return 0

    sys.stdout.write(f"Error: {outcome.error_code} {outcome.error_message}\n")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
