# AdaptiveLearn AI — AI System Specification & Governance Contract

> **Document Type**: AI Attention Monitoring Specification, Ethics & Failure Resilience Contract  
> **Status**: Living Architectural Contract (Scope: AI Attention Monitoring Only)  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Implementation Reference**: `backend/app/services/monitoring/`, `frontend/src/lib/monitoring/`

---

## 1. AI PRINCIPLES & GOVERNANCE PHILOSOPHY

AdaptiveLearn AI scopes Artificial Intelligence strictly to **Attention Monitoring** during online learning and assessment sessions:

```text
[CORE AI GOVERNANCE PRINCIPLES]
1. Single AI Scope (Attention Monitoring Only): AI does NOT perform adaptive learning, knowledge tracing, difficulty calibration, pacing estimation, or lesson/curriculum recommendation.
2. Augmentation, Not Automation: AI attention telemetry assists authorized educators with session visibility; it never replaces educators or issues automated grading/disciplinary verdicts.
3. Observational Separation: An observational telemetry signal is NEVER an accusation of malpractice.
4. Graceful Degradation: If AI monitoring or optional Gemini summarization fails or times out, core LMS workflows and assessment submissions remain 100% operational.
```

---

## 2. DESCRIPTIVE LMS LEARNING ANALYTICS (NON-AI)

Standard LMS progress and assessment statistics are computed deterministically via SQL/Python in `backend/app/services/analytics_service.py` without AI inference, difficulty calibration, or predictive recommendation logic:

| Metric | Unit / Scale | Description | Source Entity |
| :--- | :--- | :--- | :--- |
| **Score & Accuracy** | Points / Percentage | Graded assessment points and correct-answer percentage. | `AssessmentResult` |
| **Response Latency** | Seconds ($s$) | Elapsed time recorded per submitted answer. | `AttemptAnswer` |
| **Completion Progress** | Percentage ($0 \dots 100\%$) | Ratio of completed `PUBLISHED` lessons in enrolled courses. | `LessonProgress` |
| **Engagement Counts** | Event / Day Counts | Active study days and assessment submission counts. | `LessonProgress`, `AssessmentAttempt` |

---

## 3. SCOPE RETIREMENT: ADAPTIVE LEARNING ENGINE (REMOVED)

> **Historical Note:** Previous experimental adaptive rule modules (`adaptive_engine.py`, `adaptive_policy.py`, `adaptive_service.py`, `adaptive_repository.py`, `/api/v1/adaptive/*`, and `/user/recommendations`) were removed so platform AI focuses exclusively on Attention Monitoring. Core LMS progression uses standard published syllabus ordering.

---

## 4. AI OBSERVATIONAL MONITORING SPECIFICATION (`Implemented`)

> [!CRITICAL]
> **Strict Three-Tier Separation**:
> $$\text{Observed Signal} \neq \text{Interpretation} \neq \text{Disciplinary Verdict}$$

```mermaid
graph TD
    Raw["1. Raw Sensor Input (Webcam / Browser Events)"] --> Signal["2. Objective Signal Detection (e.g. FACE_ABSENT, TAB_BLUR)"]
    Signal --> Telemetry["3. Telemetry Ingestion (Timestamp, Duration, Confidence)"]
    Telemetry --> TeacherDashboard["4. Teacher Anomaly Review Screen"]
    TeacherDashboard --> HumanDecision["5. Human Educator Investigation & Decision"]

    style HumanDecision fill:#f96,stroke:#333,stroke-width:2px;
```

### 4.1. Monitoring Architecture Boundaries
The monitoring architecture is structured into discrete tiers to maintain strict privacy separation between on-device optical sensing, deterministic backend aggregation, and non-PII Gemini reasoning:

```mermaid
graph TD
    subgraph Client["Client Sensing Boundary (Explicit Student Consent)"]
        Hardware["Webcam Stream & DOM Focus"] --> Telemetry["1. Client Telemetry (State, Blur, Focus)"]
        Hardware --> OpticalInference["2. Client MediaPipe FaceLandmarker (Local WASM + .task Model)"]
    end

    subgraph Transport["Secure Realtime Transport"]
        Telemetry --> IngestAPI["REST / WebSocket Transport (Pre-Handshake Auth + Deduplication)"]
        OpticalInference --> IngestAPI
    end

    subgraph Backend["Backend Signal Processing, Aggregation & Gemini Intelligence"]
        IngestAPI --> Normalizer["3. Signal Normalization & Detectors"]
        Normalizer --> Aggregator["4. EventAggregationService (Bounded Intervals & Quality)"]
        Aggregator --> Persistence["5. PostgreSQL Audit Trail (Session / Signal / Aggregate / AuditLog)"]
        Persistence -.-> GeminiAI["6. GeminiMonitoringAnalyzer (Anonymized JSON Only, Circuit Breaker)"]
        GeminiAI --> HumanReview["7. Teacher / Admin Review Panel (Human Sole Authority)"]
    end
```

> [!IMPORTANT]
> **Architectural Boundary Note**:
> Raw video frames and facial landmark coordinates remain strictly inside the student's browser memory during local MediaPipe inference and are **never** uploaded to the backend or Google Gemini API. The backend persists only non-biometric observational telemetry, deterministic `MonitoringAggregate` time windows, and optional anonymized `GeminiAnalysis` summaries requested/reviewed by authorized educators or admins.

#### Capability Implementation Status
- **Implemented**:
  - **Layer 1 — Client-Side Computer Vision (`frontend/src/lib/monitoring/`)**: `@mediapipe/tasks-vision` `FaceLandmarker` loaded from same-origin static assets (`/mediapipe/wasm/` and `/models/face_landmarker.task` with integrity `manifest.json`), explicit student consent before camera initialization (or mandatory camera gate when assessment `require_camera=true`), synchronized WebRTC/Classroom camera lifecycle (`CAMERA_DISABLED` when student intentionally turns camera off vs `CAMERA_UNAVAILABLE` hardware/permission error vs `CAMERA_STREAM_INTERRUPTED` unexpected track drop), adaptive FPS throttling on visibility/CPU pressure, face presence (`FACE_PRESENT`, `NO_FACE_DETECTED`), multi-face detection (`MULTIPLE_FACES_DETECTED`), Euler head-pose classification (`HEAD_DIRECTION_CHANGED`, `HEAD_FORWARD`, `HEAD_DOWN`, `HEAD_AWAY`), uncalibrated approximate off-screen gaze (`POSSIBLE_OFF_SCREEN_GAZE`, including `repeated_side_glances` detection, strictly requiring eye blendshape/iris availability and never fabricated from head pose alone), ARKit blendshape facial expression & mouth-activity observation (`FACIAL_EXPRESSION_DETECTED`, `MOUTH_ACTIVITY_DETECTED`), eye-closure differentiation (`EYES_CLOSED` brief blink vs `PROLONGED_EYE_CLOSURE` $\ge 3.0\text{s}$), camera obstruction/low-confidence flagging (`LOW_DETECTION_CONFIDENCE`), pause/resume/stop controls, and strict `MediaStream`/detector cleanup on unmount.
  - **Layer 2 — Telemetry Pipeline, Ephemeral Live Inspector & Resilience (`backend/app/services/monitoring/`, `exam_proctor_relay.py`)**: `client_event_id` deduplication (`uq_obs_signals_session_client_event_id`), stale optical frame filtering while `camera_state == "camera_disabled"`, Redis-backed session ingest rate limiting (`429` backpressure with graceful fallback), timestamp drift validation, 64 KB WebSocket telemetry payload limit, pre-handshake JWT WebSocket authorization (`WS_1008_POLICY_VIOLATION`), detector normalization, cross-signal anomaly synthesis (`ANOMALY_SUSTAINED_ABSENCE`, `ANOMALY_CAMERA_DROPOUT`, `ANOMALY_STREAM_INTERRUPTED`, `ANOMALY_MULTIPLE_PERSONS`, `ANOMALY_REPEATED_STATE`, `PROLONGED_EYE_CLOSURE`), and ephemeral in-memory live inspection relay (`/api/v1/monitoring/ws/{session_id}/inspect`) streaming on-demand low-bandwidth frames only while an authorized teacher is inspecting (zero frame persistence).
  - **Deterministic Aggregation & Automatic Real-Time Gemini Analysis (`aggregator.py`, `gemini_client.py`, `service.py`)**: `EventAggregationService` computes capped active-window intervals without fabricating unmeasured gaps, classifies `ObservationDataQuality` (`HIGH`/`MEDIUM`/`LOW`/`INSUFFICIENT`) and `ObservationStatus`, and automatically updates `MonitoringAggregate`, runs `GeminiMonitoringAnalyzer` (`generateContent` with `responseMimeType: application/json`, bounded retries, timeout containment, circuit breaker protection, and Pydantic validation rejecting accusatory language), and dispatches category-isolated `TeacherAlert` rows (`camera_off`, `camera_unavailable`, `stream_interrupted`, `tab_switch`, `absence`, `distracted`, `multi_face`, `gaze_glance`, `facial_expression`, `mouth_activity`, `exam_violation`, `exam_auto_submit`) + recovery transitions + WebSocket notifications (`classroom_attention_notice`, `monitoring_alert`, `exam_violation`, `exam_auto_submitted`, `alert_resolved`) strictly to authorized teachers.
  - **Deterministic Exam Proctoring Policy (`AssessmentService.record_attempt_violation`)**: Assessments configured with `require_camera` / `prevent_tab_switch` (enabled by default for `EXAM`) enforce a client-side mandatory camera gate and server-persisted violation counter (`POST /api/v1/attempts/{attempt_id}/violations`) with automatic submission on reaching `max_violations` (default `3`). This deterministic exam-integrity rule operates independently of AI optical signals, which remain strictly observational.
  - **Governance, Config & Auditability**: Hierarchical `MonitoringConfiguration` (GLOBAL and CLASS scopes), immutable `MonitoringAuditLog` for every session/analysis/config/purge action, and configurable retention cleanup (`retention_expires_at`).

### 4.2. Signal Taxonomy
1. `CAMERA_STATE_CHANGED`, `CAMERA_DISABLED`, `CAMERA_UNAVAILABLE`, & `CAMERA_STREAM_INTERRUPTED`: Explicit differentiation between intentional student camera toggle (`camera_disabled` -> `camera_off`), hardware/permission unavailability (`camera_unavailable` / `camera_permission_denied` / `camera_error`), unexpected live track interruption (`camera_stream_interrupted`), and active stream lifecycle (`camera_stream_started`, `camera_stream_stopped`).
2. `FACE_PRESENT` / `NO_FACE_DETECTED` (alias `FACE_ABSENT`): Frame-level presence transitions and bounded heartbeats emitted only when optical inference is actively running with sufficient confidence.
3. `MULTIPLE_FACES_DETECTED` (alias `MULTIPLE_FACES`): More than one face landmark set detected within the camera frame.
4. `HEAD_DIRECTION_CHANGED`, `HEAD_FORWARD`, `HEAD_DOWN`, & `HEAD_AWAY`: Coarse Euler yaw/pitch bucket transitions and sustained posture telemetry (`forward`, `left`, `right`, `up`, `down`) extracted from facial transformation matrix or key landmarks.
5. `POSSIBLE_OFF_SCREEN_GAZE` (alias `ATTENTION_DIVERTED`) & `GAZE_FORWARD`: **Uncalibrated, approximate** blendshape/iris offset indicator (including `repeated_side_glances` rolling-window count); strictly skipped when eye data is unavailable and never inferred from head pose alone.
6. `FACIAL_EXPRESSION_DETECTED` & `MOUTH_ACTIVITY_DETECTED`: Coarse non-biometric ARKit blendshape indicators (`talking_or_whispering`, `anxious_tense`, `smiling_distracted`) for human teacher inspection; never stores facial embeddings or performs identity recognition.
7. `EYES_CLOSED` & `PROLONGED_EYE_CLOSURE`: Differentiates brief eye blinks (`< MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS`, default `3.0s`, no distraction alert) from sustained eye closure ($\ge 3.0\text{s}$).
8. `LOW_DETECTION_CONFIDENCE` / `FACE_DETECTION_UNCERTAIN` / `ATTENTION_UNCERTAIN`: Low landmark visibility/presence confidence caused by poor lighting, occlusions, or rapid motion.
9. `WINDOW_BLUR` / `WINDOW_FOCUS` / `TAB_SWITCH` / `EXAM_VIOLATION_WARNING` / `EXAM_AUTO_SUBMITTED`: Browser Page Visibility API, window focus listeners, and deterministic exam-integrity rule notifications.
10. `ANOMALY_*`: Aggregated anomaly signals (`ANOMALY_SUSTAINED_ABSENCE`, `ANOMALY_CAMERA_DROPOUT`, `ANOMALY_STREAM_INTERRUPTED`, `ANOMALY_MULTIPLE_PERSONS`, `ANOMALY_REPEATED_STATE`) synthesized strictly for human educator review.

### 4.3. Invariant Rules for Monitoring Signals
- **Observation Signal $\neq$ Cheating Verdict**: A `FACE_ABSENT`, `FACIAL_EXPRESSION_DETECTED`, or `POSSIBLE_OFF_SCREEN_GAZE` event may occur due to technical camera glitches, dropped frames, poor lighting, or dropping a pencil. AI optical signals **never** accuse or penalize students automatically.
- **No Fake AI Invariant**: Camera stream activity (`stream.active`) denotes hardware sensor lifecycle only; it is technically forbidden to synthesize `FACE_PRESENT` or gaze estimations from stream activity or browser focus.
- **Zero Automated AI Penalties**: AI optical telemetry (gaze, expression, head pose) is strictly forbidden from automatically disqualifying an exam or docking points. Deterministic 3-strike auto-submission (`POST /api/v1/attempts/{attempt_id}/violations`) applies only to explicit, institution-configured exam-integrity rules (`prevent_tab_switch` / `require_camera` hardware disconnects) and submits current student answers for standard grading without fabricating cheating verdicts.
- **Privacy Guarantee**: Zero storage of raw camera frames, video recordings, or facial biometric templates. Ephemeral teacher live inspection frames travel strictly in memory over WebSockets and are never persisted.
- **Teacher As Sole Authority**: Only authorized teachers and school administrators may review session telemetry logs and initiate human inquiry.

---

## 5. AI FAULT TOLERANCE & GRACEFUL DEGRADATION

AI services operate as resilient augmentations. Under no circumstances should an AI failure impede student learning or assessment submission.

| Failure Mode | Impact on AI Engine | System Fallback Behavior |
| :--- | :--- | :--- |
| **Redis Cache Unavailable** | Monitoring ingest rate-limiter offline. | Degrades gracefully (ADR-6); database-backed telemetry persistence continues uninterrupted. |
| **Telemetry Ingestion Timeout** | Monitoring stream packets dropped or delayed. | Client buffers packets locally; exam attempt continues unimpeded. |
| **External Gemini API Failure / Rate Limit** | Optional Layer 2 summary unavailable or circuit open. | Bypasses Gemini calls; persists deterministic `MonitoringAggregate` metrics safely (`GEMINI_FAILED`/skipped). |
