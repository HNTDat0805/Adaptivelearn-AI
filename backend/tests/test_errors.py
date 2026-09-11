"""Tests for standardized error responses and request correlation middleware."""

import pytest
from fastapi import APIRouter
from httpx import AsyncClient
from pydantic import BaseModel

from backend.app.core.errors import AppException, NotFoundError


class SamplePayload(BaseModel):
    name: str
    count: int


# Test router to trigger specific error scenarios
error_testing_router = APIRouter(prefix="/test-errors")


@error_testing_router.post("/validation")
async def trigger_validation(payload: SamplePayload) -> dict[str, str]:
    return {"message": payload.name}


@error_testing_router.get("/app-exception")
async def trigger_app_exception() -> None:
    raise AppException(
        code="CUSTOM_DOMAIN_ERROR",
        message="A domain operation failed",
        status_code=400,
        details=["detail 1", "detail 2"],
    )


@error_testing_router.get("/not-found")
async def trigger_not_found() -> None:
    raise NotFoundError("The requested entity could not be located")


@error_testing_router.get("/unexpected")
async def trigger_unexpected() -> None:
    raise RuntimeError("Simulated unexpected internal crash")


@pytest.fixture(autouse=True)
def _register_test_routes(app: object) -> None:
    from fastapi import FastAPI

    if isinstance(app, FastAPI):
        app.include_router(error_testing_router)


@pytest.mark.asyncio
async def test_404_not_found_standard_envelope(client: AsyncClient) -> None:
    """Verify standard 404 returns formatted error envelope."""
    response = await client.get("/non-existent-endpoint-path")
    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "RESOURCE_NOT_FOUND"
    assert "message" in data["error"]
    assert "request_id" in data["error"]
    assert response.headers.get("X-Request-ID") == data["error"]["request_id"]


@pytest.mark.asyncio
async def test_validation_error_envelope(client: AsyncClient) -> None:
    """Verify request validation failure returns HTTP 422 with structured details."""
    response = await client.post(
        "/test-errors/validation",
        json={"name": "test", "count": "not-an-integer"},
    )
    assert response.status_code == 422
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "VALIDATION_ERROR"
    assert len(data["error"]["details"]) > 0
    assert "loc" in data["error"]["details"][0]
    assert "msg" in data["error"]["details"][0]


@pytest.mark.asyncio
async def test_custom_app_exception_envelope(client: AsyncClient) -> None:
    """Verify AppException returns custom status code and structured details."""
    response = await client.get("/test-errors/app-exception")
    assert response.status_code == 400
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "CUSTOM_DOMAIN_ERROR"
    assert data["error"]["message"] == "A domain operation failed"
    assert data["error"]["details"] == ["detail 1", "detail 2"]


@pytest.mark.asyncio
async def test_not_found_error_envelope(client: AsyncClient) -> None:
    """Verify NotFoundError returns HTTP 404 with RESOURCE_NOT_FOUND code."""
    response = await client.get("/test-errors/not-found")
    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "RESOURCE_NOT_FOUND"
    assert "The requested entity could not be located" in data["error"]["message"]


@pytest.mark.asyncio
async def test_unhandled_exception_does_not_leak_traceback(
    client: AsyncClient,
) -> None:
    """Verify unhandled 500 error returns safe generic error without traceback."""
    response = await client.get("/test-errors/unexpected")
    assert response.status_code == 500
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert "unexpected internal server error" in data["error"]["message"].lower()
    # Traceback details should never be present in the message
    assert "Simulated unexpected internal crash" not in data["error"]["message"]


@pytest.mark.asyncio
async def test_request_id_generation_and_propagation(
    client: AsyncClient,
) -> None:
    """Verify X-Request-ID header is generated and matched in response."""
    response = await client.get("/health")
    assert response.status_code == 200
    req_id = response.headers.get("X-Request-ID")
    assert req_id is not None
    assert len(req_id) >= 16


@pytest.mark.asyncio
async def test_incoming_request_id_preserved(client: AsyncClient) -> None:
    """Verify incoming valid X-Request-ID is preserved in response."""
    custom_id = "custom-trace-id-abc-123"
    response = await client.get("/health", headers={"X-Request-ID": custom_id})
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == custom_id


@pytest.mark.asyncio
async def test_invalid_incoming_request_id_sanitized(
    client: AsyncClient,
) -> None:
    """Verify invalid X-Request-ID is replaced with new UUID."""
    unsafe_id = "<script>alert(1)</script>"
    response = await client.get("/health", headers={"X-Request-ID": unsafe_id})
    assert response.status_code == 200
    req_id = response.headers.get("X-Request-ID")
    assert req_id != unsafe_id
    assert req_id is not None
