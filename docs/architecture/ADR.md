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

---

## ADR-5: Asynchronous Database Access with SQLAlchemy 2.0 and Alembic

* **Status**: Accepted
* **Context**: Relational persistence for course management, assessment engines, and learning analytics requires high-throughput connection pooling, ACID transactional integrity, seamless async interoperability with FastAPI, and automated version-controlled schema evolution.
* **Decision**: 
  * Adopt SQLAlchemy 2.0 with the `asyncpg` asynchronous PostgreSQL driver.
  * Implement standardized entity mixins (`UUIDPrimaryKeyMixin`, `TimestampMixin` with timezone-aware UTC timestamps).
  * Use Alembic for database migrations, executing async schema upgrades driven dynamically by centralized application settings.
  * Manage request-scoped `AsyncSession` instances via FastAPI dependencies with guaranteed transactional rollback on unhandled exceptions and proper cleanup.
* **Consequences**:
  * Fully non-blocking I/O for database operations, preventing event loop starvation under heavy concurrency.
  * Deterministic, reproducible database migration pipeline supporting both online execution and offline SQL script generation.
  * Clean separation of concerns between persistence entities, repositories, and business service logic.
* **Alternatives Considered**:
  * Tortoise ORM: Less mature migration ecosystem and smaller community compared to SQLAlchemy 2.0.
  * Raw asyncpg queries: Lack of schema typing, ORM relationship mapping, and automated migration tooling.

---

## ADR-6: Redis Caching and State Management with Graceful Degradation

* **Status**: Accepted
* **Context**: Caching, rate limiting, and ephemeral realtime state require low-latency in-memory storage. However, secondary dependency outages (e.g., transient network partition or cache restart) must never cascade into total platform outages for endpoints that do not strictly require cached data.
* **Decision**:
  * Integrate `redis.asyncio` with application-lifecycle connection pooling.
  * Encapsulate Redis access within a high-level `RedisService` abstraction providing CRUD, expiration, and health probing methods.
  * Implement strict socket and connection timeouts (default 5.0s) and graceful fallback behavior: when Redis is unreachable, log structured warnings and return safe defaults (`None`, `False`, `0`) rather than crashing client requests.
  * Reflect Redis status as `degraded` (HTTP 200) in `/ready` probes when PostgreSQL remains healthy.
* **Consequences**:
  * High-performance caching with resilient fallback mechanisms during cache interruptions.
  * Application remains available and functional even during cache infrastructure maintenance.
* **Alternatives Considered**:
  * In-process LRU cache: Ineffective across multi-process container replicas and unable to share state.
  * Hard dependency on Redis: Would cause complete application downtime whenever Redis restarts.

---

## ADR-7: Pluggable Object Storage Abstraction (Local Disk & S3-Compatible Providers)

* **Status**: Accepted
* **Context**: AdaptiveLearn AI manages large binary assets (lecture videos, lecture notes, student file submissions, and AI observational artifacts). Storing large blobs in PostgreSQL degrades database performance and causes backup bloat. Different environments require different storage backends (local filesystem for offline development; AWS S3, MinIO, or Cloudflare R2 for staging/production).
* **Decision**:
  * Define an abstract `StorageService` interface specifying `upload`, `download`, `delete`, `exists`, `generate_access_url`, and `health_check`.
  * Implement `LocalStorageService` with strict directory containment and path traversal protections (`..` rejection, absolute path verification, and root boundary resolution).
  * Implement `S3StorageService` wrapping `boto3` via `asyncio.to_thread` to ensure non-blocking execution on the async event loop.
  * Provide a dynamic factory `get_storage_service()` selecting the backend via `STORAGE_BACKEND` (`"local"` | `"s3"`).
* **Consequences**:
  * Complete isolation of business logic from underlying storage providers.
  * Zero security risk of local path traversal or unauthorized filesystem escape.
  * Frictionless local development without requiring cloud credentials or external storage emulators.
* **Alternatives Considered**:
  * Database `BYTEA` storage: Degrades database performance, bloats memory buffers, and complicates backups.
  * Direct filesystem manipulation in API endpoints: Creates tight coupling and major path traversal security risks.

