# AdaptiveLearn AI — Engineering Foundation

An AI-powered Adaptive Online Learning Platform designed to deliver personalized education sequences, intelligent assessments, observational monitoring signals, and real-time educator analytics.

---

## 1. Architecture Overview

AdaptiveLearn AI is built as a **Modular Monolith** using **Python 3.12+** and **FastAPI**, backed by deterministic dependency management via **`uv`**.

```
Client (Web SPA / Mobile / External Consumers)
   │
   ▼
API / Routing Layer (/api/v1)
   │
   ├── Core Layer (Settings, Logging, Request Correlation, Centralized Error Handling)
   │
   ├── Domain Schemas (Pydantic Request & Response Contracts)
   │
   ├── Domain Services Boundary (Business Logic, Adaptive Algorithms, Signal Evaluation)
   │
   └── Data & Persistence Boundary (Models & Repositories)
```

The modular monolith structure ensures maximum development speed, strong typing, and unified testing while enabling seamless future extraction of specialized microservices (e.g., Adaptive Model, Computer Vision Monitoring, Real-time Analytics) without rewriting core business logic.

---

## 2. Repository Structure

```text
Adaptivelearn-AI/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                     # FastAPI application factory & lifespan
│   │   ├── core/                       # Cross-cutting infrastructure
│   │   │   ├── __init__.py
│   │   │   ├── config.py               # Centralized typed settings (pydantic-settings)
│   │   │   ├── logging.py              # Structured logging with request correlation
│   │   │   ├── errors.py               # Custom exceptions & global error handlers
│   │   │   └── middleware.py           # Request ID & timing middleware
│   │   ├── api/                        # HTTP transport layer
│   │   │   ├── __init__.py
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── router.py           # Central API v1 router
│   │   │       └── endpoints/
│   │   │           ├── __init__.py
│   │   │           ├── health.py       # /health (liveness) & /ready (readiness)
│   │   │           └── root.py         # /api/v1 metadata discovery
│   │   ├── models/                     # Persistence entities boundary
│   │   │   └── __init__.py
│   │   ├── schemas/                    # Pydantic data schemas & response envelopes
│   │   │   ├── __init__.py
│   │   │   ├── common.py               # Standard ErrorEnvelope & ErrorResponse
│   │   │   └── health.py               # HealthResponse, ReadyResponse, RootResponse
│   │   ├── services/                   # Business domain services boundary
│   │   │   └── __init__.py
│   │   └── repositories/               # Data access layer boundary
│   │       └── __init__.py
│   └── tests/                          # Automated test suite
│       ├── __init__.py
│       ├── conftest.py                 # Pytest fixtures & async test client
│       ├── test_config.py              # Configuration & security validation tests
│       ├── test_health.py              # Health & readiness probe tests
│       ├── test_root.py                # API v1 discovery tests
│       └── test_errors.py              # Error envelope & correlation ID tests
├── docker/
│   └── Dockerfile                      # Multi-stage production container build
├── docs/
│   └── architecture/
│       └── ADR.md                      # Architecture Decision Records
├── scripts/
│   └── validate.sh                     # All-in-one local quality gate script
├── .github/
│   └── workflows/
│       └── ci.yml                      # GitHub Actions CI quality gate
├── .dockerignore                       # Container build context exclusions
├── .env.example                        # Environment variable configuration template
├── .gitignore                          # Git tracking hygiene rules
├── docker-compose.yml                  # Local development container orchestration
├── pyproject.toml                      # Project definition & tool configurations
├── uv.lock                             # Exact reproducible dependency lockfile
└── README.md                           # Documentation & onboarding guide
```

---

## 3. Dependency Management Policy

> [!IMPORTANT]
> **Python dependencies are managed exclusively through `pyproject.toml` and `uv.lock`.**
> **Do NOT use `pip install` for project dependencies.**

* All runtime and development dependencies must be explicitly declared in `pyproject.toml`.
* Lockfiles must be maintained and verified using `uv lock --check`.
* Global Python installations and unmanaged packages are strictly prohibited.

---

## 4. Prerequisites

Ensure you have the following installed on your system:

* **Python**: `3.12` or higher
* **uv**: Fast Python package installer and resolver (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
* **Docker & Docker Compose**: (Optional, for containerized execution)

---

## 5. Local Setup & Quickstart

### 1. Clone the repository
```bash
git clone https://github.com/HNTDat0805/Adaptivelearn-AI.git
cd Adaptivelearn-AI
```

### 2. Configure Environment Variables
Copy the example environment template:
```bash
cp .env.example .env
```

Review `.env` and configure any environment-specific values as needed.

### 3. Synchronize Dependencies
Install all project dependencies into the local virtual environment using `uv`:
```bash
uv sync
```

### 4. Start the Development Server
```bash
uv run uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

The application will be accessible at:
* **Interactive API Documentation (Swagger)**: [http://localhost:8000/docs](http://localhost:8000/docs)
* **Alternative API Documentation (ReDoc)**: [http://localhost:8000/redoc](http://localhost:8000/redoc)
* **Liveness Probe**: [http://localhost:8000/health](http://localhost:8000/health)
* **Readiness Probe**: [http://localhost:8000/ready](http://localhost:8000/ready)
* **API v1 Root**: [http://localhost:8000/api/v1](http://localhost:8000/api/v1)

---

## 6. Running Quality Checks & Tests

Execute individual checks or run the comprehensive validation script:

### Comprehensive Quality Gate
```bash
./scripts/validate.sh
```

### Individual Quality Tools
* **Verify lockfile consistency**:
  ```bash
  uv lock --check
  ```
* **Format code**:
  ```bash
  uv run ruff format .
  ```
* **Check formatting**:
  ```bash
  uv run ruff format --check .
  ```
* **Run linter**:
  ```bash
  uv run ruff check .
  ```
* **Run static type checker**:
  ```bash
  uv run mypy backend/app
  ```
* **Run automated test suite**:
  ```bash
  uv run pytest -v
  ```

---

## 7. Docker & Containerization

### Run with Docker Compose
To build and run the backend locally inside a container:
```bash
docker compose up --build
```

### Build Production Docker Image
```bash
docker build -t adaptivelearn-backend -f docker/Dockerfile .
```

---

## 8. CI/CD Pipeline

The repository includes a GitHub Actions workflow (`.github/workflows/ci.yml`) that triggers on every push and pull request to `main`.

The pipeline executes the following quality gates in order:
1. **Checkout & Environment Setup**: Python 3.12 and `uv`.
2. **Lockfile Verification**: Validates `uv.lock` matches `pyproject.toml`.
3. **Dependency Sync**: Frozen deterministic install (`uv sync --frozen`).
4. **Code Formatting Check**: Ruff format validation.
5. **Linting Check**: Ruff code analysis.
6. **Type Checking**: Mypy static analysis.
7. **Automated Testing**: Pytest asynchronous test suite.

---

## 9. Security Baseline & Error Contract

* **No Hardcoded Secrets**: Secrets are loaded exclusively via environment variables using `pydantic-settings`.
* **Production Validation**: Insecure or default `SECRET_KEY` values are strictly rejected in `staging` and `production` environments.
* **Standardized Error Envelope**: All API error responses follow a uniform JSON schema without leaking server stack traces:
  ```json
  {
    "error": {
      "code": "RESOURCE_NOT_FOUND",
      "message": "Resource not found",
      "request_id": "8f3b6c2a-9e1d-4f5a-b6c7-d8e9f0a1b2c3",
      "details": []
    }
  }
  ```
* **Correlation Tracking**: Every request generates or propagates an `X-Request-ID` header, correlated across all application logs for traceability.

---

## 10. Phase 1 Scope & Non-Goals

Phase 1 establishes the **Engineering Foundation**. The following capabilities are explicitly deferred to subsequent milestones:
* Authentication & JWT Session Management (Phase 2)
* Role-Based Access Control & Permissions (Phase 2)
* Course, Class, and Lesson Management (Phase 3)
* Assessment Engine & Question Banks (Phase 4)
* Adaptive Learning Algorithms & Recommendation Models (Phase 5)
* AI Monitoring Signal Processing (Phase 6)