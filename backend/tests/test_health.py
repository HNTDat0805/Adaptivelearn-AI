"""Tests for health (liveness) and readiness probes."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_root_health_endpoint(client: AsyncClient) -> None:
    """Verify root-level GET /health returns HTTP 200 with valid schema."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["version"] == "0.1.0-test"
    assert data["environment"] == "test"
    assert "X-Request-ID" in response.headers
    assert "X-Process-Time" in response.headers


@pytest.mark.asyncio
async def test_api_v1_health_endpoint(client: AsyncClient) -> None:
    """Verify versioned GET /api/v1/health returns HTTP 200."""
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["environment"] == "test"


@pytest.mark.asyncio
async def test_root_ready_endpoint(client: AsyncClient) -> None:
    """Verify root-level GET /ready returns HTTP 200 with component statuses."""
    response = await client.get("/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("ready", "degraded")
    assert "application" in data["components"]
    assert data["components"]["application"]["status"] == "ready"
    assert "database" in data["components"]
    assert "redis" in data["components"]
    assert "storage" in data["components"]


@pytest.mark.asyncio
async def test_api_v1_ready_endpoint(client: AsyncClient) -> None:
    """Verify versioned GET /api/v1/ready returns HTTP 200."""
    response = await client.get("/api/v1/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("ready", "degraded")
    assert "application" in data["components"]
