"""Tests for API v1 root metadata endpoint."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_api_v1_root_endpoint(client: AsyncClient) -> None:
    """Verify GET /api/v1 returns metadata."""
    response = await client.get("/api/v1")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "AdaptiveLearn AI (Test)"
    assert data["version"] == "0.1.0-test"
    assert data["environment"] == "test"
    assert data["status"] == "operational"
    assert data["docs_url"] == "/docs"


@pytest.mark.asyncio
async def test_api_v1_trailing_slash(client: AsyncClient) -> None:
    """Verify GET /api/v1/ also resolves correctly."""
    response = await client.get("/api/v1/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "operational"
