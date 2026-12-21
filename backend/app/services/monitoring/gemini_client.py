"""Google Gemini AI integration for Layer 2 temporal monitoring analysis.

Uses the official Google Gemini REST v1beta API via Python stdlib urllib inside
asyncio.to_thread behind an injectable BaseGeminiTransport protocol so zero
untracked dependencies are required while preserving full async resilience,
bounded retries with exponential backoff, circuit breaking, strict JSON Schema
validation, and strict non-accusatory ethical guardrails.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import ValidationError as PydanticValidationError

from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.redis import RedisService
from backend.app.models.monitoring import (
    GeminiAnalysisStatus,
    MonitoringAggregate,
    MonitoringSession,
    ObservationSignal,
)
from backend.app.schemas.monitoring import GeminiStructuredAnalysisOutput

logger = logging.getLogger(__name__)

PROMPT_VERSION = "v1.0-observational"

GEMINI_SYSTEM_INSTRUCTION = (
    "You are an objective attention-monitoring analyst for AdaptiveLearn AI. "
    "Analyze ONLY the aggregated observational attention telemetry provided for a "
    "single session. Your sole domain is Attention Monitoring (focus, face presence, "
    "gaze, and browser tab/window focus observations). STRICT RULES: "
    "(1) Never conclude, claim, or imply that a student cheated or is dishonest. "
    "(2) Distinguish isolated single-event blips from repeated sustained patterns. "
    "(3) Note clearly that head pose and off-screen gaze estimates are approximate, "
    "uncalibrated signals that may stem from lighting, camera placement, posture, or "
    "hardware dropouts. "
    "(4) Do not invent events outside the provided timestamps or metrics, and never "
    "infer or score academic ability, knowledge mastery, or IQ. "
    "(5) Provide constructive, supportive attention-check notes for the teacher in "
    "Vietnamese, list explicit limitations of the observation data, and NEVER "
    "recommend lessons, exercises, difficulty changes, or adaptive learning paths."
)

# Gemini v1beta responseSchema matching GeminiStructuredAnalysisOutput
GEMINI_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "session_id": {"type": "STRING"},
        "analysis_summary": {"type": "STRING"},
        "observations": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "event_type": {"type": "STRING"},
                    "frequency": {"type": "INTEGER"},
                    "time_range": {
                        "type": "OBJECT",
                        "properties": {
                            "start": {"type": "STRING"},
                            "end": {"type": "STRING"},
                        },
                        "required": ["start", "end"],
                    },
                    "confidence": {"type": "NUMBER"},
                    "interpretation": {"type": "STRING"},
                },
                "required": [
                    "event_type",
                    "frequency",
                    "time_range",
                    "confidence",
                    "interpretation",
                ],
            },
        },
        "engagement_signals": {
            "type": "OBJECT",
            "properties": {
                "face_presence": {"type": "STRING"},
                "head_direction": {"type": "STRING"},
                "possible_off_screen_gaze": {"type": "STRING"},
                "data_quality": {"type": "STRING"},
            },
            "required": [
                "face_presence",
                "head_direction",
                "possible_off_screen_gaze",
                "data_quality",
            ],
        },
        "recommendations": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "action": {"type": "STRING"},
                    "reason": {"type": "STRING"},
                    "priority": {
                        "type": "STRING",
                        "enum": ["low", "medium", "high"],
                    },
                },
                "required": ["action", "reason", "priority"],
            },
        },
        "limitations": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
        },
    },
    "required": [
        "session_id",
        "analysis_summary",
        "observations",
        "engagement_signals",
        "recommendations",
        "limitations",
    ],
}


@dataclass(slots=True)
class GeminiRawResponse:
    """Low-level response envelope returned by Gemini HTTP transport."""

    status_code: int
    body_text: str
    retry_after_seconds: float | None = None


class BaseGeminiTransport(Protocol):
    """Injectable transport abstraction for calling Gemini generateContent API."""

    async def generate_content(
        self,
        *,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout_seconds: float,
    ) -> GeminiRawResponse: ...


class UrllibGeminiTransport:
    """Async wrapper over Python stdlib urllib.request for Gemini REST API calls."""

    async def generate_content(
        self,
        *,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout_seconds: float,
    ) -> GeminiRawResponse:
        def _do_post() -> GeminiRawResponse:
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme not in {"http", "https"}:
                raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r}")
            encoded = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            req = urllib.request.Request(
                url=url,
                data=encoded,
                headers=headers,
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:  # nosec B310
                    raw = resp.read().decode("utf-8", errors="replace")
                    return GeminiRawResponse(
                        status_code=int(resp.status), body_text=raw
                    )
            except urllib.error.HTTPError as http_err:
                err_body = http_err.read().decode("utf-8", errors="replace")
                retry_after: float | None = None
                if http_err.headers is not None:
                    raw_retry = http_err.headers.get("Retry-After")
                    if raw_retry:
                        try:
                            parsed_retry = float(str(raw_retry).strip())
                            if parsed_retry > 0:
                                retry_after = min(parsed_retry, timeout_seconds)
                        except ValueError:
                            retry_after = None
                return GeminiRawResponse(
                    status_code=int(http_err.code),
                    body_text=err_body,
                    retry_after_seconds=retry_after,
                )

        return await asyncio.to_thread(_do_post)


class GeminiCircuitBreaker:
    """Circuit breaker protecting LMS stability against Gemini outages.

    Supports optional Redis synchronization so failures/cooldowns are shared
    across worker processes, falling back cleanly to process-local state if
    Redis is unavailable.
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        cooldown_seconds: float = 60.0,
        *,
        redis_svc: RedisService | None = None,
    ) -> None:
        self._failure_threshold = max(1, failure_threshold)
        self._cooldown_seconds = max(1.0, cooldown_seconds)
        self._consecutive_failures = 0
        self._open_until_monotonic: float = 0.0
        self._redis_svc = redis_svc
        key_prefix = (
            f"gemini:cb:{self._failure_threshold}:{int(self._cooldown_seconds)}"
        )
        self._failures_key = f"{key_prefix}:failures"
        self._open_until_key = f"{key_prefix}:open_until"

    def is_open(self) -> bool:
        """Return True if upstream calls should currently short-circuit."""
        if self._consecutive_failures < self._failure_threshold:
            return False
        if time.monotonic() < self._open_until_monotonic:
            return True
        # Cooldown elapsed -> allow half-open probe
        return False

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._open_until_monotonic = 0.0

    def record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._failure_threshold:
            self._open_until_monotonic = time.monotonic() + self._cooldown_seconds

    async def is_open_async(self, *, redis_svc: RedisService | None = None) -> bool:
        """Check circuit state across workers via Redis, falling back locally."""
        client = redis_svc if redis_svc is not None else self._redis_svc
        if client is not None:
            try:
                raw_open_until = await client.client.get(self._open_until_key)
                if raw_open_until is not None:
                    try:
                        return time.time() < float(raw_open_until)
                    except ValueError:
                        return False
                # Redis responded definitively that no open circuit exists.
                if self._consecutive_failures >= self._failure_threshold:
                    self.record_success()
                return False
            except Exception:
                # Redis unavailable -> degrade safely to local breaker state.
                pass
        return self.is_open()

    async def record_success_async(
        self, *, redis_svc: RedisService | None = None
    ) -> None:
        """Reset local and Redis-shared circuit breaker state."""
        self.record_success()
        client = redis_svc if redis_svc is not None else self._redis_svc
        if client is not None:
            await client.delete(self._failures_key, self._open_until_key)

    async def record_failure_async(
        self, *, redis_svc: RedisService | None = None
    ) -> None:
        """Record failure locally and synchronize threshold/cooldown in Redis."""
        self.record_failure()
        client = redis_svc if redis_svc is not None else self._redis_svc
        if client is None:
            return
        ttl = max(10, int(self._cooldown_seconds) * 2)
        count = await client.incr_with_expiry(self._failures_key, ttl)
        if count is not None and count >= self._failure_threshold:
            open_until_wall = time.time() + self._cooldown_seconds
            await client.set(
                self._open_until_key,
                f"{open_until_wall:.3f}",
                ex=max(1, int(self._cooldown_seconds)),
            )

    @property
    def consecutive_failures(self) -> int:
        return self._consecutive_failures


@dataclass(slots=True)
class GeminiAnalysisOutcome:
    """Structured result of attempting a Gemini analysis run."""

    status: str
    model_name: str
    prompt_version: str
    input_payload_bytes: int
    input_snapshot: dict[str, Any]
    structured_output: GeminiStructuredAnalysisOutput | None = None
    analysis_summary: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    retry_count: int = 0
    latency_ms: float | None = None


_SHARED_CIRCUIT_BREAKERS: dict[tuple[int, float], GeminiCircuitBreaker] = {}


def get_shared_gemini_circuit_breaker(settings: Settings) -> GeminiCircuitBreaker:
    """Return a process-shared circuit breaker keyed by threshold and cooldown."""
    key = (
        max(1, settings.GEMINI_CIRCUIT_BREAKER_THRESHOLD),
        max(1.0, float(settings.GEMINI_CIRCUIT_BREAKER_COOLDOWN_SECONDS)),
    )
    breaker = _SHARED_CIRCUIT_BREAKERS.get(key)
    if breaker is None:
        breaker = GeminiCircuitBreaker(
            failure_threshold=key[0],
            cooldown_seconds=key[1],
        )
        _SHARED_CIRCUIT_BREAKERS[key] = breaker
    return breaker


def reset_shared_gemini_circuit_breakers() -> None:
    """Reset process-shared circuit breakers (used for test isolation)."""
    _SHARED_CIRCUIT_BREAKERS.clear()


class _RetryableGeminiError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after_seconds = retry_after_seconds


class _NonRetryableGeminiError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class GeminiMonitoringAnalyzer:
    """Builds minimal observation payloads, invokes Gemini API safely, and
    validates structured JSON outputs with strict schema and ethical guards.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: BaseGeminiTransport | None = None,
        circuit_breaker: GeminiCircuitBreaker | None = None,
        backoff_base_seconds: float = 0.5,
        redis_svc: RedisService | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport: BaseGeminiTransport = transport or UrllibGeminiTransport()
        self._redis_svc = redis_svc
        self._circuit_breaker = circuit_breaker or get_shared_gemini_circuit_breaker(
            self._settings
        )
        self._backoff_base_seconds = max(0.0, backoff_base_seconds)

    def build_anonymized_input(
        self,
        mon_session: MonitoringSession,
        aggregate: MonitoringAggregate,
        signals: list[ObservationSignal],
    ) -> tuple[dict[str, Any], int]:
        """Build a compact, PII-free payload bounded by GEMINI_MAX_INPUT_SIZE."""
        notable_types = {
            "NO_FACE_DETECTED",
            "FACE_ABSENT",
            "MULTIPLE_FACES_DETECTED",
            "MULTIPLE_FACES",
            "HEAD_DIRECTION_CHANGED",
            "HEAD_AWAY",
            "HEAD_DOWN",
            "EYES_CLOSED",
            "PROLONGED_EYE_CLOSURE",
            "POSSIBLE_OFF_SCREEN_GAZE",
            "GAZE_AWAY_FROM_SCREEN",
            "GAZE_FORWARD",
            "ATTENTION_DIVERTED",
            "CAMERA_UNAVAILABLE",
            "CAMERA_OCCLUDED",
            "CAMERA_DISABLED",
            "CAMERA_STREAM_INTERRUPTED",
            "LOW_VISIBILITY",
            "LOW_DETECTION_CONFIDENCE",
            "TAB_SWITCH",
            "WINDOW_BLUR",
            "ANOMALY_SUSTAINED_ABSENCE",
            "ANOMALY_MULTIPLE_PERSONS",
            "ANOMALY_CAMERA_DROPOUT",
            "ANOMALY_STREAM_INTERRUPTED",
            "ANOMALY_REPEATED_STATE",
        }
        compact_events = [
            {
                "event_type": sig.signal_type,
                "value": sig.signal_value,
                "confidence": round(float(sig.confidence), 3),
                "timestamp": sig.timestamp.isoformat(),
            }
            for sig in signals
            if sig.signal_type in notable_types
        ][:120]

        payload: dict[str, Any] = {
            "session_metadata": {
                "session_id": str(mon_session.id),
                "status": mon_session.status,
                "camera_state": mon_session.camera_state,
                "window_start": aggregate.window_start.isoformat(),
                "window_end": aggregate.window_end.isoformat(),
            },
            "aggregated_statistics": {
                "total_monitoring_duration_seconds": (
                    aggregate.total_monitoring_duration_seconds
                ),
                "face_presence_duration_seconds": (
                    aggregate.face_presence_duration_seconds
                ),
                "no_face_duration_seconds": aggregate.no_face_duration_seconds,
                "multiple_face_occurrences": aggregate.multiple_face_occurrences,
                "head_direction_changes": aggregate.head_direction_changes,
                "possible_off_screen_gaze_duration_seconds": (
                    aggregate.possible_off_screen_gaze_duration_seconds
                ),
                "average_detection_confidence": aggregate.average_detection_confidence,
                "camera_availability_ratio": aggregate.camera_availability_ratio,
                "low_confidence_count": aggregate.low_confidence_count,
                "total_events_count": aggregate.total_events_count,
                "observation_data_quality": aggregate.observation_data_quality,
                "preliminary_observation_status": aggregate.observation_status,
            },
            "event_frequency": aggregate.event_counts,
            "head_direction_distribution": aggregate.head_direction_distribution,
            "timeline_segments": aggregate.timeline_segments[:30],
            "observation_events": compact_events,
        }

        max_bytes = self._settings.GEMINI_MAX_INPUT_SIZE
        raw_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")

        # Progressively trim events & timeline segments if payload exceeds budget
        while len(raw_bytes) > max_bytes and len(payload["observation_events"]) > 0:
            current_events = payload["observation_events"]
            keep = max(0, len(current_events) // 2)
            payload["observation_events"] = current_events[:keep]
            raw_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")

        while len(raw_bytes) > max_bytes and len(payload["timeline_segments"]) > 0:
            current_segs = payload["timeline_segments"]
            keep_segs = max(0, len(current_segs) // 2)
            payload["timeline_segments"] = current_segs[:keep_segs]
            raw_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")

        return payload, len(raw_bytes)

    @staticmethod
    def _extract_candidate_text(raw_json: dict[str, Any]) -> str:
        candidates = raw_json.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise ValueError("Gemini response contained no candidates.")
        content = candidates[0].get("content", {})
        parts = content.get("parts", [])
        if not isinstance(parts, list) or not parts:
            raise ValueError("Gemini candidate contained no parts.")
        text_chunks = [
            str(part["text"])
            for part in parts
            if isinstance(part, dict) and "text" in part
        ]
        combined = "".join(text_chunks).strip()
        if not combined:
            raise ValueError("Gemini candidate text was empty.")
        # Strip accidental markdown code fences if returned
        if combined.startswith("```"):
            lines = combined.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip().startswith("```"):
                lines = lines[:-1]
            combined = "\n".join(lines).strip()
        return combined

    def _parse_and_validate_output(
        self, raw_body: str, expected_session_id: str
    ) -> GeminiStructuredAnalysisOutput:
        try:
            envelope = json.loads(raw_body)
        except json.JSONDecodeError as exc:
            raise _RetryableGeminiError(
                "GEMINI_INVALID_JSON", f"Upstream response is not valid JSON: {exc}"
            ) from exc

        try:
            candidate_text = self._extract_candidate_text(envelope)
            parsed_payload = json.loads(candidate_text)
        except (ValueError, json.JSONDecodeError) as exc:
            raise _RetryableGeminiError(
                "GEMINI_INVALID_JSON",
                f"Gemini candidate text is not valid JSON: {exc}",
            ) from exc

        if not isinstance(parsed_payload, dict):
            raise _RetryableGeminiError(
                "GEMINI_SCHEMA_INVALID",
                "Gemini output root must be a JSON object.",
            )

        # Ensure session_id matches target session strictly
        if str(parsed_payload.get("session_id") or "").strip() != expected_session_id:
            parsed_payload["session_id"] = expected_session_id

        try:
            return GeminiStructuredAnalysisOutput.model_validate(parsed_payload)
        except PydanticValidationError as exc:
            raise _RetryableGeminiError(
                "GEMINI_SCHEMA_INVALID",
                f"Gemini output failed schema validation: {exc}",
            ) from exc

    async def analyze_session(
        self,
        mon_session: MonitoringSession,
        aggregate: MonitoringAggregate,
        signals: list[ObservationSignal],
        *,
        enabled_override: bool | None = None,
    ) -> GeminiAnalysisOutcome:
        """Analyze aggregated session telemetry with Gemini, honoring config,
        timeouts, retries with exponential backoff, and circuit breaker state.
        """
        input_snapshot, input_bytes = self.build_anonymized_input(
            mon_session, aggregate, signals
        )
        model_name = self._settings.GEMINI_MODEL
        is_enabled = (
            enabled_override
            if enabled_override is not None
            else self._settings.is_gemini_monitoring_enabled
        )

        if not is_enabled:
            return GeminiAnalysisOutcome(
                status=GeminiAnalysisStatus.SKIPPED_DISABLED.value,
                model_name=model_name,
                prompt_version=PROMPT_VERSION,
                input_payload_bytes=input_bytes,
                input_snapshot=input_snapshot,
                error_code="GEMINI_DISABLED",
                error_message=(
                    "Gemini AI monitoring analysis is disabled in server configuration."
                ),
            )

        api_key = (self._settings.gemini_api_key_unmasked or "").strip()
        if (
            not api_key
            or "your-gemini" in api_key.lower()
            or "placeholder" in api_key.lower()
        ):
            return GeminiAnalysisOutcome(
                status=GeminiAnalysisStatus.SKIPPED_DISABLED.value,
                model_name=model_name,
                prompt_version=PROMPT_VERSION,
                input_payload_bytes=input_bytes,
                input_snapshot=input_snapshot,
                error_code="GEMINI_API_KEY_MISSING",
                error_message=(
                    "Valid GEMINI_API_KEY is not configured on backend server."
                ),
            )

        if await self._circuit_breaker.is_open_async(redis_svc=self._redis_svc):
            return GeminiAnalysisOutcome(
                status=GeminiAnalysisStatus.CIRCUIT_OPEN.value,
                model_name=model_name,
                prompt_version=PROMPT_VERSION,
                input_payload_bytes=input_bytes,
                input_snapshot=input_snapshot,
                error_code="GEMINI_CIRCUIT_OPEN",
                error_message=(
                    "Gemini circuit breaker is temporarily open after "
                    "repeated upstream failures."
                ),
            )

        base_url = self._settings.GEMINI_API_BASE_URL.rstrip("/")
        url = f"{base_url}/models/{model_name}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }
        generation_config: dict[str, Any] = {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "responseSchema": GEMINI_RESPONSE_SCHEMA,
        }
        if model_name.strip().lower().startswith("gemini-2.5"):
            # Disable slow reasoning tokens so structured telemetry parsing
            # completes well inside the default API request timeout.
            generation_config["thinkingConfig"] = {"thinkingBudget": 0}

        request_body: dict[str, Any] = {
            "systemInstruction": {
                "parts": [{"text": GEMINI_SYSTEM_INSTRUCTION}],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                "Analyze the following anonymized observational "
                                "telemetry summary and return strict JSON "
                                "conforming to the schema.\n"
                                f"{json.dumps(input_snapshot, separators=(',', ':'))}"
                            )
                        }
                    ],
                }
            ],
            "generationConfig": generation_config,
        }

        max_retries = self._settings.GEMINI_MAX_RETRIES
        timeout = self._settings.gemini_request_timeout_resolved
        started_monotonic = time.perf_counter()
        last_code = "GEMINI_API_ERROR"
        last_msg = "Unknown Gemini invocation failure."
        attempts_made = 0

        for attempt in range(max_retries + 1):
            attempts_made = attempt
            retry_delay_override: float | None = None
            try:
                raw_resp = await asyncio.wait_for(
                    self._transport.generate_content(
                        url=url,
                        headers=headers,
                        payload=request_body,
                        timeout_seconds=timeout,
                    ),
                    timeout=timeout,
                )

                if raw_resp.status_code in (400, 401, 403, 404):
                    raise _NonRetryableGeminiError(
                        "GEMINI_AUTH_OR_REQUEST_ERROR",
                        (
                            "Gemini API returned non-retryable status "
                            f"{raw_resp.status_code}."
                        ),
                    )

                if raw_resp.status_code == 429:
                    raise _RetryableGeminiError(
                        "GEMINI_RATE_LIMITED",
                        "Gemini API returned transient status 429 (quota/rate limit).",
                        retry_after_seconds=raw_resp.retry_after_seconds,
                    )

                if raw_resp.status_code >= 500:
                    raise _RetryableGeminiError(
                        "GEMINI_API_ERROR",
                        f"Gemini API returned transient status {raw_resp.status_code}.",
                        retry_after_seconds=raw_resp.retry_after_seconds,
                    )

                if raw_resp.status_code < 200 or raw_resp.status_code >= 300:
                    raise _RetryableGeminiError(
                        "GEMINI_API_ERROR",
                        f"Unexpected Gemini API status {raw_resp.status_code}.",
                    )

                structured = self._parse_and_validate_output(
                    raw_resp.body_text, str(mon_session.id)
                )
                latency_ms = round(
                    (time.perf_counter() - started_monotonic) * 1000.0, 2
                )
                await self._circuit_breaker.record_success_async(
                    redis_svc=self._redis_svc
                )
                return GeminiAnalysisOutcome(
                    status=GeminiAnalysisStatus.COMPLETED.value,
                    model_name=model_name,
                    prompt_version=PROMPT_VERSION,
                    input_payload_bytes=input_bytes,
                    input_snapshot=input_snapshot,
                    structured_output=structured,
                    analysis_summary=structured.analysis_summary,
                    retry_count=attempt,
                    latency_ms=latency_ms,
                )
            except TimeoutError as exc:
                last_code = "GEMINI_TIMEOUT"
                last_msg = f"Gemini request timed out after {timeout}s ({exc})."
            except urllib.error.URLError as exc:
                last_code = "GEMINI_NETWORK_ERROR"
                last_msg = f"Gemini network error: {exc.reason}"
            except _RetryableGeminiError as exc:
                last_code = exc.code
                last_msg = exc.message
                retry_delay_override = exc.retry_after_seconds
            except _NonRetryableGeminiError as exc:
                last_code = exc.code
                last_msg = exc.message
                break
            except Exception as exc:
                last_code = "GEMINI_UNEXPECTED_ERROR"
                last_msg = f"Unexpected error calling Gemini API: {exc}"

            if attempt < max_retries:
                if retry_delay_override is not None and retry_delay_override > 0:
                    await asyncio.sleep(min(retry_delay_override, timeout))
                elif self._backoff_base_seconds > 0:
                    await asyncio.sleep(self._backoff_base_seconds * (2**attempt))

        if last_code != "GEMINI_AUTH_OR_REQUEST_ERROR":
            await self._circuit_breaker.record_failure_async(redis_svc=self._redis_svc)

        latency_ms = round((time.perf_counter() - started_monotonic) * 1000.0, 2)
        logger.warning(
            "gemini_analysis_failed session_id=%s code=%s retries=%d msg=%s",
            mon_session.id,
            last_code,
            attempts_made,
            last_msg,
        )
        return GeminiAnalysisOutcome(
            status=GeminiAnalysisStatus.FAILED.value,
            model_name=model_name,
            prompt_version=PROMPT_VERSION,
            input_payload_bytes=input_bytes,
            input_snapshot=input_snapshot,
            error_code=last_code,
            error_message=last_msg,
            retry_count=attempts_made,
            latency_ms=latency_ms,
        )
