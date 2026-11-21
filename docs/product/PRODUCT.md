# AdaptiveLearn AI — Product Specification

> **Document Type**: Authoritative Product Specification  
> **Status**: Living Contract  
> **Target Audience**: Product Managers, Software Engineers, AI Researchers, Quality Assurance  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  

---

## 1. PRODUCT OVERVIEW

**AdaptiveLearn AI** is an AI-powered adaptive online learning platform designed to provide a tailored, personalized educational experience for students, comprehensive class visibility for teachers, and robust management capabilities for educational institutions.

### 1.1. Problem Statement
Traditional Learning Management Systems (LMS) deliver uniform, static curricula to all learners regardless of comprehension speeds, prior knowledge, or learning curves. Students struggling on foundational concepts fall behind without timely assistance, while advanced students experience disengagement from repetitive material. Simultaneously, educators face substantial administrative burdens and lack real-time insights into student struggle points during independent study and remote assessments.

### 1.2. The Solution
AdaptiveLearn AI integrates core learning management with an automated, rule-governed **AI Adaptive Learning Engine**, real-time **Learning Analytics**, and non-intrusive **Observational Monitoring Telemetry**. The platform continuously analyzes assessment performance and engagement signals to adjust content difficulty, suggest targeted remediations, dynamically pace curricula, and provide educators with early warning risk indicators.

### 1.3. System Scope
- **Core Learning Management**: User authentication, course and class administration, curriculum authoring (video/document lessons), student enrollment, assessment creation, and automated objective grading.
- **Continuous Learning Analytics**: Computation of scores, accuracy %, response latency, topic mastery levels, and study engagement metrics.
- **Adaptive Personalization**: Data-driven recommendations of next best lessons, difficulty level calibration (Beginner, Intermediate, Advanced), pacing estimation, and remediation triggers.
- **Exam Session Observational Telemetry**: Client-side monitoring signal capture (camera state lifecycle, browser tab/window focus) to generate objective observation telemetry.
- **Teacher Intelligence**: Real-time classroom visibility, cohort analytics, academic risk indicators, and human-in-the-loop intervention dispatch.

### 1.4. Non-Goals (Out of Scope)
- **Not an Automated Cheating Accusation Engine**: The platform strictly generates observational signals; it **never** automatically convicts, accuses, penalizes, or fails students for perceived malpractice.
- **Not a Replacement for Educators**: AI provides telemetry and guidance; teachers retain sole authority over grading decisions, academic discipline, and curriculum approvals.
- **Not an Unguided Chatbot**: The system does not use open-ended, unconstrained LLM text generation to invent curricula outside teacher-approved lesson repositories.
- **Not a Generic Social Network**: Direct social messaging, user walls, and open public forums are outside the platform boundary.

---

## 2. ACTORS & ROLE RESPONSIBILITIES

AdaptiveLearn AI enforces a strict **2-role Role-Based Access Control (RBAC) model (`ADMIN` and `USER`)** combined with **resource-level ownership and enrollment authorization**:

- **`ADMIN`**: System administrator with full platform governance, user oversight, and unrestricted system-wide access.
- **`USER`**: Standard authenticated user. Business capabilities (learning vs. teaching/authoring) are determined by resource relationships (`Course.creator_id`, `Class.teacher_id`, `Enrollment.student_id`) rather than static legacy `STUDENT` or `TEACHER` RBAC roles.

```mermaid
graph TD
    Admin["Administrator (RBAC: ADMIN)"] -->|Provisions & Audits| Platform[AdaptiveLearn AI Platform]
    Instructor["Course Author / Class Instructor (RBAC: USER + Resource Owner)"] -->|Authors & Manages| Courses[Courses, Classes & Assessments]
    Instructor -->|Monitors & Intervenes| ClassAnalytics[Class Analytics & Risk Alerts]
    Learner["Enrolled Learner (RBAC: USER + Enrollment)"] -->|Enrolls & Studies| Lessons[Lesson Content & Assessments]
    Learner -->|Generates Telemetry| AdaptiveEngine[Adaptive Learning Engine]
    AdaptiveEngine -->|Tailored Guidance| Learner
```

### 2.1. Learning Responsibilities (`USER` via Class Enrollment)
- Enrolls in classes via invite codes or instructor assignments.
- Consumes multimedia learning materials (structured text, video lectures, document attachments).
- Takes diagnostic quizzes, assignments, and timed examinations.
- Receives immediate feedback, detailed attempt scorecards, and historical learning progress.
- Receives personalized recommendations (next lessons, remediation exercises, review items).
- Participates in monitored assessment sessions with explicit camera/system permissions.

### 2.2. Teaching & Authoring Responsibilities (`USER` via Course/Class Ownership)
- Creates and organizes courses (`Course.creator_id`), classes (`Class.teacher_id`), lesson modules, video lectures, and document resources.
- Authors question banks with multiple question types (single choice, multi-choice, true/false) and tags them with educational topics.
- Creates and schedules assessments with time limits, passing thresholds, and publication windows.
- Reviews student submissions, attempt logs, and automated grading results for owned courses/classes.
- Monitors live examination sessions via real-time observational anomaly telemetry feeds.
- Inspects class-level analytics, identifying common topic bottlenecks and individual students at academic risk.
- Dispatches manual interventions (guidance notes, prerequisite assignments, attempt resets).

### 2.3. System Administration Responsibilities (`ADMIN` Role)
- Manages institutional settings, AI policy configurations, and global system governance.
- Oversees user accounts and role assignments (`USER`, `ADMIN`).
- Audits security logs, authentication attempts, and privilege delegations.
- Oversees storage usage, background job health, and system readiness probes.

---

## 3. CORE CAPABILITIES

### 3.1. Online Learning Management
- **Hierarchical Curricula**: Course $\rightarrow$ Class $\rightarrow$ Lesson $\rightarrow$ Content (Video / Document). Teacher ownership and class enrollment barriers prevent unauthorized IDOR access.
- **Content Delivery**: Streaming video delivery, document attachments, file upload boundary validation (50 MB limit, MIME verification), pluggable storage.
- **Student Progress**: Lesson completion tracking, granular percentage calculation, idempotent progress updates, comprehensive learning history timeline.

### 3.2. Assessment System
- **Question Banks**: Authoring single choice, multiple choice, and true/false questions tagged with topics and points.
- **Snapshot Immutability**: Freezes immutable question snapshots at the moment of assessment publication, ensuring past exam records remain intact.
- **Attempt Lifecycle**: Timed attempts, countdown enforcement, idempotent answer recording, automated objective grading upon submission.

### 3.3. Learning Analytics
- Continuous tracking of scores, accuracy %, response time latencies, and active study velocity.
- Exponential moving average computation for granular topic mastery ($0.0 \dots 1.0$).
- Historical timeline of student study activities, attempts, and progress over customizable windows (7d, 30d, 90d, all).

### 3.4. AI Adaptive Learning
- **Deterministic Personalization**: Mathematically calibrated difficulty levels (`Beginner`, `Intermediate`, `Advanced`).
- **Remediation Directives**: Flags topics where mastery falls below 60% and suggests targeted prerequisite reviews.
- **Pacing Estimation**: Evaluates velocity into `accelerated`, `normal`, or `supported` pacing states.
- **Next-Best Action**: Recommends the optimal next study step with human-readable explanations.

### 3.5. AI Observational Monitoring
- **Objective Telemetry Capture**: Client-side monitoring signals (camera lifecycle state, page visibility, window blur/focus).
- **Backend Aggregation**: Evaluates sliding window signals to synthesize anomaly indicators (`ANOMALY_SUSTAINED_ABSENCE`, `ANOMALY_CAMERA_DROPOUT`).
- **Ethical Boundary**: Strictly observational. Automated accusations, penalties, or attempt cancellations are technically forbidden.

### 3.6. Teacher Intelligence (`Implemented`)
- **Authorization Model**: Available to `USER` accounts who are assigned as class instructors (`Class.teacher_id == user.id`) and platform `ADMIN` users, without requiring a separate `TEACHER` role.
- **Real-Time Session Monitor**: Live dashboard displaying student assessment status with observational telemetry indicators and class-scoped WebSocket streaming.
- **Early Warning Risk Indicators**: Rule-based risk detection (`inactivity`, `struggle`, and observational monitoring signals) with alert lifecycle triage (`acknowledge`, `resolve`) and deduplication.
- **Class Mastery Analytics**: Aggregated visualization of topic comprehension, score distributions, and engagement metrics across entire classes.
- **Intervention Dispatcher**: Workflows enabling class instructors to document targeted pedagogical interventions and remediation guidance.

---

## 4. PRODUCT BOUNDARIES & DECISION MATRIX

| Decision / Action | System Role | Human Role |
| :--- | :--- | :--- |
| **Objective Assessment Grading** | Automatically calculates scores based on defined answer keys. | Teacher can manually override question points or regrade. |
| **Subjective / Essay Grading** | `Planned`: May provide rubrics or preliminary assist. | **Solely human decision**: Teacher assigns final grade. |
| **Lesson Recommendations** | Dynamically suggests next lessons or review modules. | Student may choose to follow or explore course catalog. |
| **Exam Cheating Conclusions** | **Strictly Prohibited**: Records observational telemetry only. | **Solely human decision**: Teacher investigates and decides. |
| **Exam Attempt Reset / Extension** | None. | Teacher explicitly authorizes reset or time extension. |
| **Course & Class Enrollment** | Validates enrollment codes and access constraints. | Teacher/Admin manages invitations and rosters. |
