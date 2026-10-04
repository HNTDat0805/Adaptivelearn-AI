# AdaptiveLearn AI — AI System Specification & Governance Contract

> **Document Type**: AI Algorithmic Specification, Ethics & Failure Resilience Contract  
> **Status**: Living Architectural Contract  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Implementation Reference**: `backend/app/services/adaptive_engine.py`  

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

## 2. SECTION A: LEARNING ANALYTICS SPECIFICATION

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

## 3. SECTION B: ADAPTIVE LEARNING ENGINE SPECIFICATION

The Adaptive Learning Engine operates in a closed-loop feedback cycle:

```mermaid
graph LR
    Input["1. Student Action & Telemetry"] --> Features["2. Feature Extraction & Metric Aggregation"]
    Features --> Decision["3. Deterministic Rule Evaluation"]
    Decision --> Recommendation["4. Recommendation Formulation"]
    Recommendation --> Output["5. UI Guidance Delivery"]
    Output --> Action["6. Student Acts on Guidance"]
    Action --> Input
```

### 3.1. Difficulty Calibration Rules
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

### 3.2. Pacing Estimation
Pacing is categorized into three discrete states:
- `accelerated`: High lesson completion velocity with sustained accuracy $\ge 85\%$.
- `normal`: Steady completion rates meeting standard course timelines.
- `supported`: Irregular completion intervals or repeated assessment attempts requiring additional teacher scaffolding.

### 3.3. Explainable Recommendation Structure
Recommendations must **NEVER** be delivered as bare ungrounded IDs. Every recommendation payload must adhere to the schema:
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

## 4. SECTION C: AI OBSERVATIONAL MONITORING SPECIFICATION (`Planned`)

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

### 4.1. Signal Taxonomy
1. `CAMERA_STATE_CHANGED`: Physical webcam toggle, permission revocation, or stream disruption.
2. `FACE_ABSENT`: Student face not detected in viewport for sustained duration ($> 10\text{s}$).
3. `ATTENTION_DIVERTED`: Sustained facial pose orientation deviated from viewport ($> 15\text{s}$).
4. `MULTIPLE_PERSONS_DETECTED`: Secondary face visible in the camera frame.
5. `WINDOW_BLUR_OR_TAB_SWITCH`: Browser Page Visibility API triggers indicating loss of exam window focus.

### 4.2. Invariant Rules for Monitoring Signals
- **Signals are Telemetry, Not Evidence of Fraud**: A `FACE_ABSENT` event may occur due to technical camera glitches, dropped frames, poor lighting, or dropping a pencil.
- **Zero Automated Actions**: The system is technically forbidden from automatically disqualifying an exam, submitting answers, or docking points based on monitoring telemetry.
- **Teacher As Sole Authority**: Only authorized teachers and school administrators may review session telemetry logs and initiate human inquiry.

---

## 5. SECTION D: AI FAULT TOLERANCE & GRACEFUL DEGRADATION

AI services must operate as resilient augmentations. Under no circumstances should an AI failure impede student learning or assessment submission.

| Failure Mode | Impact on AI Engine | System Fallback Behavior |
| :--- | :--- | :--- |
| **Redis Cache Unavailable** | Ephemeral state and rate limits offline. | Degrades gracefully (ADR-6). Serves rule evaluation directly from database queries. |
| **Telemetry Ingestion Timeout** | Monitoring stream packets dropped or delayed. | Client buffers packets locally; exam attempt continues unimpeded. |
| **Rule Engine Exception** | Failed recommendation calculation. | Logs error with `request_id`; falls back to default sequential course syllabus order. |
| **External AI API Rate Limit** | Third-party inference unavailable. | Bypasses external calls; engages local deterministic rule sets. |
