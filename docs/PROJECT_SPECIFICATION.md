# AdaptiveLearn AI — Product Specification

> **Document Type**: Authoritative Product Specification  
> **Status**: Living Contract  
> **Target Audience**: Product Managers, Software Engineers, AI Researchers, Quality Assurance  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  

---

## 1. PRODUCT OVERVIEW

**AdaptiveLearn AI** is an advanced, AI-powered adaptive online learning platform designed to provide a tailored, personalized educational experience for students, comprehensive class visibility for teachers, and robust management capabilities for educational institutions.

### 1.1. The Problem
Traditional Learning Management Systems (LMS) present uniform, static curricula to all learners regardless of varying comprehension speeds, background knowledge, or cognitive strengths. Students who struggle on foundational concepts often fall behind without timely intervention, while advanced students experience disengagement from repetitive material. Concurrently, educators face significant administrative burdens and lack real-time, actionable insights into student struggle points during independent study and remote examinations.

### 1.2. The Solution
AdaptiveLearn AI integrates core learning management with an automated, rule-governed **AI Adaptive Learning Engine**, real-time **Learning Analytics**, and non-intrusive **Observational Monitoring Telemetry**. The platform continuously analyzes student assessment performance and engagement signals to adjust content difficulty, suggest targeted remediations, dynamically pace curricula, and provide educators with early warning indicators.

### 1.3. System Scope
- **Core Learning Management**: User authentication, course and class administration, curriculum authoring (video/document lessons), student enrollment, assessment creation, and automated grading.
- **Continuous Learning Analytics**: Computation of scores, accuracy, latency (response time), topic mastery levels, and study engagement metrics.
- **Adaptive Personalization**: Data-driven recommendations of next best lessons, difficulty level calibration (Beginner, Intermediate, Advanced), pacing estimation, and remediation triggers.
- **Exam Session Observational Telemetry**: Client-side monitoring signal capture (face presence, gaze direction, tab blur) to generate non-intrusive observation telemetry.
- **Teacher Intelligence**: Real-time classroom visibility, cohort analytics, academic risk indicators, and human-in-the-loop intervention dispatch.

### 1.4. Non-Goals (What the System Does NOT Do)
- **Not an Automated Cheating Accusation Engine**: The platform strictly generates observational signals; it **NEVER** automatically convicts, accuses, or fails students for perceived malpractice.
- **Not a Replacement for Educators**: AI provides telemetry and guidance; teachers retain sole authority over grading decisions, academic discipline, and curriculum approvals.
- **Not an Unguided Chatbot**: The system does not use open-ended, unconstrained LLM text generation to invent curricula outside teacher-approved lesson repositories.
- **Not a Generic Social Network**: Social media features (unrestricted direct messaging, user walls, open forums) are outside the platform boundary.

---

## 2. ACTORS & ROLE RESPONSIBILITIES

AdaptiveLearn AI defines three primary system actors governed by strict Role-Based Access Control (RBAC):

```mermaid
graph TD
    Admin[Administrator] -->|Provisions & Audits| Platform[AdaptiveLearn AI Platform]
    Teacher[Teacher / Instructor] -->|Authors & Manages| Courses[Courses, Classes & Assessments]
    Teacher -->|Monitors & Intervenes| ClassAnalytics[Class Analytics & Risk Alerts]
    Student[Student / Learner] -->|Enrolls & Studies| Lessons[Lesson Content & Assessments]
    Student -->|Generates Telemetry| AdaptiveEngine[Adaptive Learning Engine]
    AdaptiveEngine -->|Tailored Guidance| Student
```

### 2.1. Student (Learner)
- Enrolls in classes via invite codes or teacher assignments.
- Consumes multimedia learning materials (structured text, video lectures, document attachments).
- Takes diagnostic quizzes, assignments, and timed examinations.
- Receives immediate feedback, detailed attempt scorecards, and historical learning progress.
- Receives personalized recommendations (next lessons, remediation exercises, review items).
- Participates in monitored assessment sessions with explicit camera/system permissions.

### 2.2. Teacher (Instructor)
- Creates and organizes courses, classes, lesson modules, video lectures, and document resources.
- Authors question banks with multiple question types (single choice, multi-choice, true/false) and tags them with educational topics.
- Creates and schedules assessments with time limits, passing thresholds, and publication windows.
- Reviews student submissions, attempt logs, and automated grading results.
- Monitors live examination sessions via real-time observational anomaly telemetry feeds.
- Inspects class-level analytics, identifying common topic bottlenecks and individual students at academic risk.
- Dispatches manual interventions (guidance notes, prerequisite assignments, attempt resets).

### 2.3. Administrator
- Manages institutional settings, school calendar periods, and global system configurations.
- Provisions user accounts and assigns initial roles (Teacher, Student, Admin).
- Audits security logs, authentication attempts, and privilege delegations.
- Oversees storage usage, background job health, and system readiness probes.

---

## 3. CORE LMS CAPABILITIES

| Domain | Status | Specification Summary |
| :--- | :---: | :--- |
| **Authentication & RBAC** | `Current` | Argon2id password security, stateless HS256 JWT tokens, refresh token rotation, revocation blacklist, and role/permission guardrails. |
| **Course & Class Management** | `Current` | Hierarchical curricula: Course -> Class -> Lesson -> Content (Video/Document). Teacher ownership and class enrollment barriers prevent IDOR access. |
| **Content Delivery** | `Current` | Streaming video delivery, secure document downloads, file upload boundary validation (50 MB limit, MIME verification), pluggable storage. |
| **Assessment System** | `Current` | Question banks, immutable question snapshots on publication, attempt lifecycle tracking, automated objective grading, time limit enforcement. |
| **Student Progress** | `Current` | Lesson completion tracking, granular percentage calculation, idempotent progress updates, comprehensive learning history timeline. |

---

## 4. AI ADAPTIVE LEARNING SPECIFICATION

The Adaptive Learning Engine personalizes the student educational journey based on verifiable evidence rather than speculative estimation.

```mermaid
sequenceDiagram
    participant Student as Student
    participant LMS as LMS & Assessment
    participant Engine as Adaptive Learning Engine
    participant Teacher as Teacher
    
    Student->>LMS: Submits Quiz / Completes Lesson
    LMS->>Engine: Dispatches Learning Evidence (Score, Latency, Mastery)
    Engine->>Engine: Evaluates Accuracy & Pacing Rules
    Engine->>Student: Delivers Calibrated Difficulty & Remediation Recommendation
    opt Student at Academic Risk
        Engine->>Teacher: Dispatches Early Warning Risk Indicator
    end
```

### 4.1. Input Telemetry Signals
1. **Assessment Score & Accuracy**: Percentage of correct questions overall and segmented per learning topic.
2. **Response Latency**: Elapsed seconds per question and average completion duration relative to expected baseline.
3. **Attempt History**: Frequency of re-attempts, score trajectory (improving, stagnant, declining).
4. **Topic Mastery Level**: Cumulative historical proficiency per topic (0.0 to 1.0 scale).
5. **Learning Velocity & Frequency**: Study frequency (daily active lessons) and inter-lesson completion intervals.
6. **Engagement Events**: Content playback completion, document view status, assessment submission consistency.

### 4.2. Algorithmic Output Directives
- **Difficulty Calibration**:
  - `Beginner`: Accuracy < 60% or prolonged response latency (> 1.5x expected).
  - `Intermediate`: Accuracy between 60% and 85% with steady response times.
  - `Advanced`: Accuracy > 85% with rapid, confident response times (< 0.8x expected).
- **Remediation Directives**: When a student demonstrates < 60% mastery on a prerequisite topic, the engine automatically flags the topic and recommends prerequisite review lessons before allowing progression.
- **Pacing Estimation**: Evaluates student study intervals to designate pacing as `accelerated`, `normal`, or `supported`.
- **Next-Best Action**: Suggests the optimal next step (e.g., proceed to next sequential lesson, practice weak topic questions, review lecture video).

---

## 5. AI OBSERVATIONAL MONITORING SPECIFICATION

> [!IMPORTANT]
> **Core Architectural Invariant**: `Observation Signal ≠ Cheating Verdict`  
> The monitoring system acts strictly as an objective telemetry collection pipeline for remote examination sessions. It **never** automates disciplinary action, exam termination, or academic dishonesty accusations.

### 5.1. Observational Telemetry Signals (`Planned`)
- **Camera State**: Tracks camera enabled/disabled status and permission lifecycle events.
- **Face Presence / Absence**: Detects if the student's face is clearly visible in the video frame, occluded, or completely absent for sustained durations (> 10 seconds).
- **Gaze & Attention Tracking**: Computes coarse facial orientation to detect sustained attention away from the examination viewport.
- **Screen & Browser Focus**: Captures standard Page Visibility API events (tab switching, window blur, browser minimization).
- **Multiple Person Detection**: Detects if secondary individuals enter the camera's field of view.
- **Anomaly Telemetry Packets**: Packets containing `{ timestamp, signal_type, confidence_score, duration_seconds }` transmitted securely to the server.

### 5.2. Ethical & Pedagogical Guardrails
- **Human Review Requirement**: Only the assigned teacher or exam supervisor may review flagged session logs.
- **Confidence Calibration**: Fleeting movements, camera autofocus adjustments, or natural blinks must be filtered by temporal smoothing to prevent false positives.
- **Zero Automated Sanctions**: The system cannot automatically deduct points, cancel attempts, or submit failing grades based on monitoring signals.

---

## 6. TEACHER INTELLIGENCE SPECIFICATION

The Teacher Intelligence subsystem transforms raw telemetry into actionable classroom management insights.

### 6.1. Capabilities (`Planned`)
- **Real-Time Exam Session Monitor**: A live dashboard displaying active student assessment sessions with color-coded observational telemetry status (Normal, Review Suggested).
- **Early Warning Student Risk Indicators**: Algorithmic detection of students falling behind based on declining accuracy trends, missed deadlines, or repeated assessment failures.
- **Class-Level Mastery Heatmaps**: Aggregated visualization of topic comprehension across entire classes, revealing common stumbling blocks and curriculum bottlenecks.
- **Actionable Intervention Dispatcher**: One-click workflows enabling teachers to message struggling students, assign targeted remediation worksheets, or extend assessment deadlines.

---

## 7. PRODUCT BOUNDARIES & DECISION MATRIX

| Decision / Action | System Role | Human Role |
| :--- | :--- | :--- |
| **Objective Assessment Grading** | Automatically calculates scores based on defined answer keys. | Teacher can manually override question points or regrade. |
| **Subjective / Essay Grading** | `Planned`: May provide rubrics or preliminary assist. | **Solely human decision**: Teacher assigns final grade. |
| **Lesson Recommendations** | Dynamically suggests next lessons or review modules. | Student may choose to follow or explore course catalog. |
| **Exam Cheating Conclusions** | **Strictly Prohibited**: Records observational telemetry only. | **Solely human decision**: Teacher investigates and decides. |
| **Exam Attempt Reset / Extension** | None. | Teacher explicitly authorizes reset or time extension. |
| **Course & Class Enrollment** | Validates enrollment codes and access constraints. | Teacher/Admin manages invitations and rosters. |
