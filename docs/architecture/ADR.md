# Architecture Decision Records (ADR) — AdaptiveLearn AI

## ADR-1: Standardized Python Dependency Management with `uv` and `pyproject.toml`

* **Status**: Accepted
* **Context**: Python dependency management historically suffered from fragmentation (`requirements.txt`, `pip`, `setup.py`, `poetry`, `pipenv`). AdaptiveLearn AI requires deterministic builds, reproducible CI/CD environments, fast resolution, and strict lockfile discipline across development, containerization, and production.
* **Decision**: Manage all project dependencies exclusively through `pyproject.toml` and `uv.lock` using `uv`. Prohibit `pip install`, `pip freeze`, and untracked global package installations.
* **Consequences**:
  * Lightning-fast dependency installation and resolution in CI and Docker builds.
  * 100% deterministic environments across developer machines and production containers.
  * Single source of truth for dependencies and tool configurations (`ruff`, `mypy`, `pytest`).

---

## ADR-2: Modular Monolith Architecture

* **Status**: Accepted
* **Context**: AdaptiveLearn AI will eventually provide complex functionality including adaptive learning engines, observational monitoring, student assessment, and analytics. Premature microservices introduce high operational overhead, distributed transaction complexity, and deployment friction.
* **Decision**: Adopt a modular monolith architecture with strict layer and domain boundaries:
  * `core/`: Cross-cutting infrastructure (configuration, logging, error handling, middleware).
  * `api/`: Versioned transport layer and HTTP routing (`/api/v1`).
  * `schemas/`: Request and response data contracts (Pydantic).
  * `models/`: Domain entities and database persistence boundary.
  * `services/`: Business domain logic independent of HTTP frameworks.
  * `repositories/`: Data access abstraction layer.
* **Consequences**:
  * Rapid feature development with unified codebase maintenance and testability.
  * Future microservice extraction (e.g., AI Service, Monitoring Service, Analytics Service) without rewriting domain business logic.

---

## ADR-3: Centralized Typed Configuration via Pydantic Settings

* **Status**: Accepted
* **Context**: Environment configuration and secrets must be safe, validated, and externalized across local, staging, and production environments without hardcoded fallback credentials.
* **Decision**: Implement a typed `Settings` class powered by `pydantic-settings`. Enforce strict production validators that reject weak or default secrets on startup. Provide `.env.example` as a template and disallow committing `.env`.
* **Consequences**:
  * Type-safe access to application settings across all modules.
  * Fail-fast protection preventing insecure secret deployments in staging/production.
  * Clear documentation and separation of environment configuration.

---

## ADR-4: Request Correlation and Standardized API Error Envelope

* **Status**: Accepted
* **Context**: Clients and downstream consumers need predictable error responses, while operators require traceable logs across async request lifecycles without exposing internal system details or stack traces to clients.
* **Decision**:
  1. Implement `RequestCorrelationMiddleware` that assigns or validates a sanitized `X-Request-ID` and measures execution time (`X-Process-Time`).
  2. Implement structured logging with a custom filter binding `request_id` to all log records.
  3. Standardize all API error responses into a uniform JSON error envelope:
     ```json
     {
       "error": {
         "code": "ERROR_CODE",
         "message": "Human readable message",
         "request_id": "uuid",
         "details": []
       }
     }
     ```
* **Consequences**:
  * Immediate traceability of bugs from client error reports to server log records.
  * Prevention of internal stack trace leakage in production.
  * Consistent and unambiguous client-side error parsing.
