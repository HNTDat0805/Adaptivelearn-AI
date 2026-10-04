# AdaptiveLearn AI — Security & Privacy Specification

> **Document Type**: Authoritative Security & Privacy Governance Standard  
> **Status**: Living Architectural Standard  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Reference**: [docs/architecture/ADR.md](file:///home/tandat/Desktop/Project/Adaptivelearn-AI/docs/architecture/ADR.md) (ADR-3)  

---

## 1. AUTHENTICATION SECURITY BASELINE

### 1.1. Password Security (Argon2id)
- **Algorithm**: Argon2id via `pwdlib` / `passlib` with cryptographic salt uniqueness.
- **Parameters**: High-entropy memory and time cost settings resistant to GPU/ASIC brute-force cracking.
- **Invariants**: Plaintext passwords are never logged, never cached in memory, and never persisted in database storage. Automatic rehash detection upgrades legacy hashes upon successful login.

### 1.2. JWT Lifecycle & Signature Enforcement
- **Algorithm**: Enforces **HS256** exclusively. Unsecured tokens (`alg: none`) or mismatched asymmetric algorithms are strictly rejected.
- **Claims Verification**:
  - `sub`: Unique UUID v4 user identifier.
  - `exp`: Explicit expiration timestamp (Default: 30 minutes for Access Tokens, 7 days for Refresh Tokens).
  - `iat`: Issued-at timestamp preventing pre-dated tokens.
  - `jti`: Cryptographically random UUID v4 token identifier used for revocation.
  - `iss`: Issuer verification (`adaptivelearn-backend`).
  - `aud`: Audience verification (`adaptivelearn-api`).
- **Token Blacklisting**: Logout and security invalidations register the token's `jti` in a fast Redis blacklist with TTL matching the remaining token lifetime.

---

## 2. AUTHORIZATION & RBAC CONTROLS

The platform enforces multi-layered authorization: Role-Based Access Control (RBAC) combined with strict Resource-Level Ownership validation.

```text
[RBAC PERMISSION MATRIX]
┌─────────────────────────┬──────────────┬──────────────┬──────────────┐
│ Resource / Action       │ Student      │ Teacher      │ Admin        │
├─────────────────────────┼──────────────┼──────────────┼──────────────┤
│ Manage Users & Roles    │ Denied       │ Denied       │ Full Access  │
│ Create Courses/Lessons  │ Denied       │ Own Courses  │ Full Access  │
│ Upload Video/Documents  │ Denied       │ Own Courses  │ Full Access  │
│ Publish Assessments     │ Denied       │ Own Courses  │ Full Access  │
│ Take Assessment Attempt │ Enrolled Only│ Denied       │ Denied       │
│ View Exam Questions     │ Active Exam  │ Own Courses  │ Full Access  │
│ View Personal Analytics │ Own Data     │ Own Students │ Full Access  │
│ View Class Analytics    │ Denied       │ Own Classes  │ Full Access  │
│ View Monitoring Feeds   │ Denied       │ Own Classes  │ Full Access  │
└─────────────────────────┴──────────────┴──────────────┴──────────────┘
```

### 2.1. Insecure Direct Object Reference (IDOR) Defenses
1. **Student Isolation**: Endpoints verify that the authenticated `current_user.id` matches the target resource owner or that the student holds an active `Enrollment` in the parent class.
2. **Teacher Class Scoping**: Teachers may only view, edit, or grade assessments for courses and classes where `course.teacher_id == current_user.id`.

---

## 3. SECRETS HYGIENE & CONFIGURATION MANAGEMENT

> [!CAUTION]
> **Zero Secrets in Version Control**: Never commit credentials, private keys, database passwords, or operational secrets to Git.

### 3.1. Enforcement Controls
- `.env` is permanently excluded via `.gitignore`.
- `.env.example` provides an audited template with non-sensitive placeholder values.
- In production (`APP_ENV=production`), `pydantic-settings` executes strict startup validators that immediately crash the server if:
  - `SECRET_KEY` is shorter than 32 characters or contains strings like `insecure`, `replace`, or `secret`.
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
- **Clear Notice**: Students are explicitly notified before entering an assessment that requires observational telemetry.
- **No Automated Sanctions**: Monitoring telemetry serves purely as human review markers; algorithms are technically prohibited from altering grades or concluding fraud.
- **Audit Logging**: Every access to student monitoring logs by teachers or administrators generates an immutable entry in `AuditLog`.
