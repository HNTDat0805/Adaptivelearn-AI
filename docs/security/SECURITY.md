# AdaptiveLearn AI — Security & Privacy Specification

> **Document Type**: Authoritative Security & Privacy Governance Standard  
> **Status**: Living Architectural Standard  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Reference**: [ARCHITECTURE.md](../architecture/ARCHITECTURE.md) (ADR-3)  

---

## 1. AUTHENTICATION SECURITY BASELINE

### 1.1. Password Security (Argon2id)
- **Algorithm**: Argon2id via `pwdlib` / `passlib` with cryptographically secure random salts.
- **Parameters**: High-entropy memory and time cost parameters resistant to GPU/ASIC brute-force cracking.
- **Invariants**: Plaintext passwords are never logged, never cached in memory, and never persisted in database storage. Automatic rehash detection upgrades legacy hashes upon successful login.

### 1.2. JWT Lifecycle & Signature Enforcement
- **Algorithm**: Enforces **HS256** exclusively. Unsecured tokens (`alg: none`) or mismatched asymmetric algorithms are strictly rejected.
- **Claims Verification**:
  - `sub`: Unique UUID v4 user identifier.
  - `exp`: Explicit expiration timestamp (Default: 30 minutes for Access Tokens, 7 days for Refresh Tokens).
  - `iat`: Issued-at timestamp preventing pre-dated tokens.
  - `jti`: Cryptographically random UUID v4 token identifier used for revocation tracking.
  - `iss`: Issuer verification (`adaptivelearn-backend`).
  - `aud`: Audience verification (`adaptivelearn-api`).
- **Token Blacklisting**: Logout and security invalidations register the token's `jti` in a fast Redis blacklist with TTL matching the remaining token lifetime.

---

## 2. AUTHORIZATION & RBAC CONTROLS

The platform enforces a **strict 2-role RBAC system (`USER` and `ADMIN`)** combined with **Resource-Level Ownership and Membership validation**, centrally defined in [`backend/app/core/authorization.py`](../../backend/app/core/authorization.py) (`SystemRole`, `SystemPermission`, `ALLOWED_SYSTEM_ROLES`, `DEFAULT_USER_PERMISSIONS`, `is_admin`, `has_role`, `can_manage_*`, and `assert_*_ownership`):
- **`ADMIN`**: System administrator with full platform governance (`/api/v1/admin/*`) and unrestricted access across all courses, classes, assessments, analytics, and monitoring resources.
- **`USER`**: Standard authenticated platform user. Business capabilities (learning vs. teaching/authoring) are governed by explicit RBAC permissions (`DEFAULT_USER_PERMISSIONS`), resource ownership (`Course.creator_id`, `Class.teacher_id`, `Assessment.creator_id`), and enrollment (`Enrollment.student_id`), never by client-supplied role flags or implicit attributes such as `is_superuser`.
- **Strict Role Whitelist**: Any JWT, admin filter, or role update carrying legacy or unknown roles outside `{"USER", "ADMIN"}` (such as `"STUDENT"`, `"TEACHER"`, `"SUPER_ADMIN"`, `"INSTRUCTOR"`, or `"GUEST"`) is rejected fail-closed (`401 INVALID_TOKEN` or `422 VALIDATION_ERROR`).

```text
[RBAC & RESOURCE AUTHORIZATION MATRIX]
┌─────────────────────────┬───────────────────────────────────────────┬──────────────┐
│ Resource / Action       │ USER (Resource-Scoped)                    │ ADMIN        │
├─────────────────────────┼───────────────────────────────────────────┼──────────────┤
│ Manage Users & Roles    │ Denied (403 FORBIDDEN_ROLE)               │ Full Access  │
│ Create New Course       │ Allowed (becomes Course.creator_id)       │ Full Access  │
│ Manage Course / Lessons │ Own Courses (creator_id == user.id)       │ Full Access  │
│ Upload Video/Documents  │ Own Courses (creator_id == user.id)       │ Full Access  │
│ Manage Class / Roster   │ Own Course or Class (teacher_id==user.id) │ Full Access  │
│ Publish Assessments     │ Own Course or Class Instructor            │ Full Access  │
│ Take Assessment Attempt │ Enrolled Students Only                    │ Full Access  │
│ View Personal Analytics │ Own Data + Enrolled Students (Instructor) │ Full Access  │
│ Teacher Intelligence    │ Own Classes (Class.teacher_id == user.id) │ Full Access  │
│ View Monitoring Feeds   │ Own Session or Class/Course Instructor    │ Full Access  │
└─────────────────────────┴───────────────────────────────────────────┴──────────────┘
```

### 2.1. Insecure Direct Object Reference (IDOR) Defenses
1. **Learner Isolation**: Endpoints verify that the authenticated `current_user.id` matches the target resource owner or that the user holds an active `Enrollment` in the parent class.
2. **Instructor Resource Scoping**: Course, class, assessment, and Teacher Intelligence endpoints verify that a non-admin `USER` is the course creator (`course.creator_id == current_user.id`) or assigned class instructor (`class_.teacher_id == current_user.id`); otherwise `403 Forbidden` is raised.

---

## 3. SECRETS HYGIENE & CONFIGURATION MANAGEMENT

> [!CAUTION]
> **Zero Secrets in Version Control**: Never commit credentials, private keys, database passwords, or operational secrets to Git.

### 3.1. Enforcement Controls
- `.env` is permanently excluded via `.gitignore`.
- `.env.example` provides an audited template with non-sensitive placeholder values.
- In production (`APP_ENV=production`), `pydantic-settings` executes strict startup validators that immediately crash the server if:
  - `SECRET_KEY` is shorter than 32 characters or contains insecure words (`insecure`, `replace`, `secret`).
  - `JWT_SECRET_KEY` uses insecure default keys.
  - S3 storage is enabled without a valid bucket name.

---

## 4. PRIVACY & STUDENT DATA PROTECTION

AdaptiveLearn AI adheres strictly to the **Data Minimization Principle**: we collect only the minimum telemetry strictly required to deliver adaptive learning and exam integrity.

```text
[DATA MINIMIZATION RULES]
1. Never collect continuous raw high-resolution video streams permanently.
2. Never store biometric face embeddings or personal biometric templates.
3. Telemetry capture during exams requires explicit user consent and visible browser indicators.
4. Speculative data collection ("hoarding data because it might be useful later") is forbidden.
```

### 4.1. Sensitive Data Classification & Lifecycle

| Data Classification | Examples | Retention Policy | Access Control |
| :--- | :--- | :--- | :--- |
| **Identity & Account** | Email, Full Name, Passwords | Retained until account deletion. | Encrypted at rest, self + Admin access only. |
| **Academic Records** | Course enrollments, lesson progress, grades | Permanent academic history. | Student, Class Teacher, Admin. |
| **Assessment Telemetry** | Question answers, response latencies | Retained for course duration (e.g. 1 year). | Student, Class Teacher, Admin. |
| **Observational Telemetry** | Head orientation flags, window blur events | Ephemeral (90 days post-exam, then purged). | Class Teacher during review, Admin. |
| **Raw Camera Frames** | Ephemeral browser video stream | **Processed in-memory on client or discarded immediately**. Zero permanent raw video storage. | Client browser runtime only. |

### 4.2. Monitoring Telemetry Ethical Guardrails
- **Clear Notice & Explicit Consent**: Students are explicitly notified and must consent before client-side MediaPipe optical sensing activates the webcam; sessions support user/educator pause, resume, and immediate resource disposal.
- **No Automated Sanctions**: Monitoring telemetry and Gemini observational summaries serve purely as human review markers; algorithms are technically prohibited from altering grades or concluding fraud (enforced in Pydantic response validation).
- **Zero-PII Gemini Minimization**: Requests sent to the Gemini API strip emails, student names, and IP addresses, transmitting only anonymized session UUIDs, duration/ratio aggregates, and discrete event counts within `GEMINI_MAX_INPUT_SIZE`.
- **Audit Logging & Retention**: Every session lifecycle transition, teacher/admin inspection, Gemini trigger, configuration update, and retention purge creates an immutable `MonitoringAuditLog` record, and expired sessions are pruned via `retention_expires_at`.

---

## 5. PRODUCTION HARDENING & DEFENSE IN DEPTH (PHASE 11)

### 5.1. Account Enumeration Timing Defenses
- Login endpoints enforce uniform execution duration for nonexistent accounts by calculating `verify_password` against a precomputed fixed Argon2id dummy hash (`DUMMY_PASSWORD_HASH`).
- Identical `401 Unauthorized` responses with code `INVALID_CREDENTIALS` are returned regardless of whether the email exists or the password was incorrect.

### 5.2. HTTP Security Headers
- `X-Content-Type-Options: nosniff` strictly prevents browser MIME-type sniffing.
- `X-Frame-Options: DENY` blocks framing and clickjacking attacks.
- `X-XSS-Protection: 0` disables legacy buggy browser filters in favor of modern Content-Security-Policy.
- `Referrer-Policy: strict-origin-when-cross-origin` preserves user privacy on outbound links.
- `Permissions-Policy: camera=(self), microphone=(), geolocation=()` restricts hardware access strictly to same-origin cameras for proctoring.
- `Strict-Transport-Security: max-age=31536000; includeSubDomains` enforced in staging/production or HTTPS requests.
- `Content-Security-Policy`: Restricts resource sources to `'self'` plus `'wasm-unsafe-eval'` (`script-src`) and `blob:` (`worker-src`) required strictly by local self-hosted MediaPipe WASM WebWorkers (no third-party CDN script origins).

### 5.3. Request Size Bounding & DoS Mitigation
- `RequestSizeLimitMiddleware` intercepts requests exceeding `MAX_REQUEST_BODY_SIZE_BYTES` (default: 10 MB) with `HTTP 413 Payload Too Large`.
- Multi-part streaming document uploads are isolated and bounded by `MAX_DOCUMENT_UPLOAD_SIZE_BYTES` (default: 50 MB) processed chunk-by-chunk without full memory buffering.

### 5.4. File Upload Sanitization
- Rejects filenames containing control characters or embedded null bytes (`\x00`).
- Rejects path traversal patterns (`..`, `/`, `\`).
- Prohibits executable double extensions (`.exe`, `.bat`, `.cmd`, `.sh`, `.bin`, `.py`, `.js`, `.html`, `.php`, `.vbs`, etc.).
- Normalizes and sanitizes filename stems to alphanumeric characters, dashes, and underscores.

### 5.5. Log Sanitization & Sensitive Data Redaction
- `SensitiveDataFilter` automatically scans all log messages and arguments via compiled regex patterns.
- Automatically redacts passwords, tokens, `x-goog-api-key` headers, Gemini API keys, and JWT string signatures (`[REDACTED]`, `[REDACTED_JWT]`) before output to stdout.

### 5.6. AI Failure Isolation & Graceful Fallback
- Attention monitoring detectors, interval aggregation, and optional Gemini observational analysis are strictly isolated from core LMS and assessment grading paths.
- Gemini API errors, invalid payloads, or timeouts open the circuit breaker cleanly without interrupting assessment timers, submissions, or database transactions.

