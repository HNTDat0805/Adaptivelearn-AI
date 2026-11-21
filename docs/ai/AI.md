# AdaptiveLearn AI — AI System Specification & Governance Contract

> **Document Type**: AI Algorithmic Specification, Ethics & Failure Resilience Contract  
> **Status**: Living Architectural Contract  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Implementation Reference**: `backend/app/services/adaptive_engine.py`, `backend/app/services/monitoring/`  

---

## 1. AI PRINCIPLES & GOVERNANCE PHILOSOPHY

AdaptiveLearn AI treats artificial intelligence as an **augmentation layer**, not an opaque, unaccountable decision-maker.

```text
[CORE AI GOVERNANCE PRINCIPLES]
1. Determinism over Opacity: Rule evaluation must be explainable, reproducible, and verifiable.
2. Augmentation, Not Automation: AI assists students with guidance and teachers with visibility; it does not replace educators.
3. Observational Separation: An observational telemetry signal is NEVER an accusation of malpractice.
4. Graceful Degradation: If AI systems fail or time out, the core learning platform remains 100% operational.
```

---

## 2. LEARNING ANALYTICS SPECIFICATION

### 2.1. Telemetry Ingestion Inputs
The analytics subsystem continuously ingests empirical student interaction telemetry:

| Input Signal | Unit / Scale | Description | Source Entity |
| :--- | :--- | :--- | :--- |
| **Score** | Points ($0 \dots \text{max}$) | Absolute points awarded on assessment attempts. | `AssessmentResult` |
| **Accuracy** | Percentage ($0.0 \dots 100.0\%$) | Ratio of correct answers to total attempted questions. | `AssessmentResult` |
| **Response Latency** | Seconds ($s$) | Elapsed time between question presentation and answer submission. | `AttemptAnswer` |
| **Attempt History** | Count & Frequency | Number of attempts per assessment and score delta over time. | `AssessmentAttempt` |
| **Topic Mastery** | Score ($0.0 \dots 1.0$) | Weighted exponential moving average of performance per topic. | Computed |
| **Learning Velocity** | Lessons / Day | Rate of completed curriculum modules over 7d/30d windows. | `LessonProgress` |
| **Engagement Events** | Event Counts | Frequency of active study days, video completions, and document reads. | Computed |

### 2.2. Derived Analytical Outputs
- **Topic Mastery Vector**: A normalized breakdown across curriculum topics identifying masteries ($\ge 0.85$), competencies ($0.60 - 0.84$), and deficits ($< 0.60$).
- **Difficulty Recommendation Signal**: Feeds the adaptive engine with calibrated difficulty thresholds.
- **Academic Risk Flags**: Identifies learners whose performance or engagement exhibits sharp negative drops.

---

## 3. ADAPTIVE LEARNING ENGINE SPECIFICATION

The Adaptive Learning Engine operates in a closed-loop feedback cycle governed by strict pipeline separation:

```text
Raw Learning Events (Quiz answers, timestamps, lesson completion)
       ↓
Learning Analytics (Accuracy, latency, attempt frequency)
       ↓
Mastery Estimation (Weighted moving average per topic)
       ↓
Adaptive Decision (Deterministic difficulty boundary evaluation)
       ↓
Recommendation Formulation (Explainable next-best action)
```

```mermaid
graph LR
    Input["1. Student Action & Telemetry"] --> Analytics["2. Learning Analytics & Feature Aggregation"]
    Analytics --> Mastery["3. Mastery Estimation Vector"]
    Mastery --> Decision["4. Deterministic Rule Evaluation"]
    Decision --> Recommendation["5. Recommendation Formulation"]
    Recommendation --> Output["6. UI Guidance Delivery"]
    Output --> Action["7. Student Acts on Guidance"]
    Action --> Input
```

### 3.1. Algorithmic Pipeline & Feature Contracts
1. **Raw Telemetry Inputs**:
   - `attempt_answers`: Selected options, response duration ($s$), question ID.
   - `assessment_results`: Final score, accuracy %, passed boolean.
   - `lesson_progress`: Completion flag, progress percentage, completion timestamp.
2. **Mastery Estimation Formula**:
   - Cumulative historical proficiency per topic on a $0.0 \dots 1.0$ scale.
   - Topics with mastery $< 0.60$ trigger prerequisite remediation flags.
3. **Model / Rule Classification**:
   - **Current (`Implemented`)**: Deterministic, rule-governed mathematical evaluation. Fully auditable, explainable, and reproducible without stochastic variance.
   - **Future Modeling (`Candidate / Future Option — TBD`)**: Bayesian Knowledge Tracing (BKT) or Item Response Theory (IRT) algorithms may be introduced only upon formal evaluation and approval. No unverified statistical models are deployed.
4. **Fallback Mechanism**:
   - If the adaptive engine encounters an exception or missing state, it logs a structured warning with `request_id` and falls back gracefully to standard sequential course syllabus order. Learning is never blocked.

### 3.2. Difficulty Calibration Rules
Difficulty calibration is evaluated dynamically using multi-factor performance boundaries:
- **Beginner Difficulty**:
  - Condition: Accuracy $< 60\%$ on recent attempts OR average response latency $> 1.5\times$ target baseline.
  - Action: Prioritizes foundational concepts, instructional videos, and lower-complexity exercises.
- **Intermediate Difficulty**:
  - Condition: Accuracy between $60\%$ and $85\%$ with steady response latency.
  - Action: Maintains standard syllabus progression with balanced practice quizzes.
- **Advanced Difficulty**:
  - Condition: Accuracy $> 85\%$ with rapid, confident latency ($< 0.8\times$ baseline).
  - Action: Recommends advanced challenge problems and accelerated lesson modules.

### 3.3. Pacing Estimation
Pacing is categorized into three discrete states:
- `accelerated`: High lesson completion velocity with sustained accuracy $\ge 85\%$.
- `normal`: Steady completion rates meeting standard course timelines.
- `supported`: Irregular completion intervals or repeated assessment attempts requiring additional teacher scaffolding.

### 3.4. Explainable Recommendation Schema
Recommendations must **never** be delivered as bare ungrounded IDs. Every recommendation payload adheres to the schema:
```json
{
  "item_id": "819d2bc4-3d3a-4721-97a6-133d84963663",
  "item_type": "lesson",
  "title": "Quadratic Equations Review",
  "reason": "Recent accuracy on Algebra topics was 45%. Reviewing this prerequisite lesson will build necessary mastery.",
  "priority": "HIGH",
  "target_topic": "Algebra - Quadratics",
  "confidence_score": 0.92,
  "rule_version": "v1.0-deterministic",
  "evaluated_at": "2026-10-04T06:24:00Z"
}
```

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
  - **Layer 1 — Client-Side Computer Vision (`frontend/src/lib/monitoring/`)**: `@mediapipe/tasks-vision` `FaceLandmarker` loaded from same-origin static assets (`/mediapipe/wasm/` and `/models/face_landmarker.task` with integrity `manifest.json`), explicit student consent before camera initialization, adaptive FPS throttling on visibility/CPU pressure, face presence (`FACE_PRESENT`, `NO_FACE_DETECTED`), multi-face detection (`MULTIPLE_FACES_DETECTED`), Euler head-pose classification (`HEAD_DIRECTION_CHANGED`), uncalibrated approximate off-screen gaze (`POSSIBLE_OFF_SCREEN_GAZE`), camera obstruction/low-confidence flagging (`LOW_DETECTION_CONFIDENCE`), hardware loss (`CAMERA_UNAVAILABLE`), pause/resume/stop controls, and strict `MediaStream`/detector cleanup on unmount.
  - **Layer 2 — Telemetry Pipeline & Resilience (`backend/app/services/monitoring/`)**: `client_event_id` deduplication (`uq_obs_signals_session_client_event_id`), Redis-backed session ingest rate limiting (`429` backpressure with graceful fallback), timestamp drift validation, 64 KB WebSocket payload limit, pre-handshake JWT WebSocket authorization (`WS_1008_POLICY_VIOLATION`), detector normalization, and cross-signal anomaly synthesis (`ANOMALY_SUSTAINED_ABSENCE`, `ANOMALY_CAMERA_DROPOUT`, `ANOMALY_MULTIPLE_PERSONS`, `ANOMALY_REPEATED_STATE`).
  - **Deterministic Aggregation & Gemini Analysis (`aggregator.py`, `gemini_client.py`)**: `EventAggregationService` computes capped active-window intervals without fabricating unmeasured gaps, classifies `ObservationDataQuality` (`HIGH`/`MEDIUM`/`LOW`/`INSUFFICIENT`) and `ObservationStatus`, and feeds anonymized, bounded (`GEMINI_MAX_INPUT_SIZE`) JSON payloads to Google Gemini `generateContent` (`responseMimeType: application/json`) with bounded retries, timeout containment, circuit breaker protection, and Pydantic validation rejecting accusatory language.
  - **Governance, Config & Auditability**: Hierarchical `MonitoringConfiguration` (GLOBAL and CLASS scopes), immutable `MonitoringAuditLog` for every session/analysis/config/purge action, and configurable retention cleanup (`retention_expires_at`).

### 4.2. Signal Taxonomy
1. `CAMERA_STATE_CHANGED` & `CAMERA_UNAVAILABLE`: Physical webcam toggle, permission revocation, obstruction, or stream lifecycle events (`camera_stream_started`, `camera_stream_stopped`, `camera_unavailable`, `camera_permission_denied`, `camera_error`).
2. `FACE_PRESENT` / `NO_FACE_DETECTED` (alias `FACE_ABSENT`): Frame-level presence transitions and bounded heartbeats emitted only when optical inference is actively running with sufficient confidence.
3. `MULTIPLE_FACES_DETECTED` (alias `MULTIPLE_FACES`): More than one face landmark set detected within the camera frame.
4. `HEAD_DIRECTION_CHANGED`: Coarse Euler yaw/pitch bucket transitions (`forward`, `left`, `right`, `up`, `down`) extracted from facial transformation matrix or key landmarks.
5. `POSSIBLE_OFF_SCREEN_GAZE` (alias `ATTENTION_DIVERTED`): **Uncalibrated, approximate** blendshape/iris offset indicator; subject to seating angle, eyeglasses, and camera placement limitations.
6. `LOW_DETECTION_CONFIDENCE` / `FACE_DETECTION_UNCERTAIN` / `ATTENTION_UNCERTAIN`: Low landmark visibility/presence confidence caused by poor lighting, occlusions, or rapid motion.
7. `WINDOW_BLUR` / `WINDOW_FOCUS` / `TAB_SWITCH`: Browser Page Visibility API and window focus listeners indicating exam viewport focus shifts.
8. `ANOMALY_*`: Aggregated anomaly signals (`ANOMALY_SUSTAINED_ABSENCE`, `ANOMALY_CAMERA_DROPOUT`, `ANOMALY_MULTIPLE_PERSONS`, `ANOMALY_REPEATED_STATE`) synthesized strictly for human educator review.

### 4.3. Invariant Rules for Monitoring Signals
- **Observation Signal $\neq$ Cheating Verdict**: A `FACE_ABSENT` or `TAB_SWITCH` event may occur due to technical camera glitches, dropped frames, poor lighting, or dropping a pencil. The system **never** accuses or penalizes students automatically.
- **No Fake AI Invariant**: Camera stream activity (`stream.active`) denotes hardware sensor lifecycle only; it is technically forbidden to synthesize `FACE_PRESENT` or gaze estimations from stream activity or browser focus.
- **Zero Automated Actions**: The system is technically forbidden from automatically disqualifying an exam, submitting answers, or docking points based on monitoring telemetry.
- **Privacy Guarantee**: Zero storage of raw camera frames, video recordings, or facial biometric templates. Only non-biometric observational telemetry signals are ingested and persisted.
- **Teacher As Sole Authority**: Only authorized teachers and school administrators may review session telemetry logs and initiate human inquiry.

---

## 5. AI FAULT TOLERANCE & GRACEFUL DEGRADATION

AI services operate as resilient augmentations. Under no circumstances should an AI failure impede student learning or assessment submission.

| Failure Mode | Impact on AI Engine | System Fallback Behavior |
| :--- | :--- | :--- |
| **Redis Cache Unavailable** | Ephemeral state and rate limits offline. | Degrades gracefully (ADR-6). Serves rule evaluation directly from database queries. |
| **Telemetry Ingestion Timeout** | Monitoring stream packets dropped or delayed. | Client buffers packets locally; exam attempt continues unimpeded. |
| **Rule Engine Exception** | Failed recommendation calculation. | Logs error with `request_id`; falls back to default sequential course syllabus order. |
| **External AI API Rate Limit** | Third-party inference unavailable. | Bypasses external calls; engages local deterministic rule sets. |
