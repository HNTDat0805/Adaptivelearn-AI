"""Common response and error schemas."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    """Detailed validation or field-level error information."""

    model_config = ConfigDict(extra="ignore")

    loc: list[str | int] | None = Field(
        default=None,
        description="Path to the field that caused the error",
    )
    msg: str = Field(
        ...,
        description="Descriptive error message for the specific field",
    )
    type: str | None = Field(
        default=None,
        description="Error type identifier",
    )


class ErrorEnvelope(BaseModel):
    """Standardized error envelope payload."""

    model_config = ConfigDict(extra="ignore")

    code: str = Field(
        ...,
        description="Machine-readable uppercase error code",
        examples=["VALIDATION_ERROR", "RESOURCE_NOT_FOUND", "INTERNAL_SERVER_ERROR"],
    )
    message: str = Field(
        ...,
        description="Human-readable explanation of the error",
    )
    request_id: str | None = Field(
        default=None,
        description="Correlation ID associated with the request for diagnostic tracing",
    )
    details: list[Any] = Field(
        default_factory=list,
        description="Optional list of error details (e.g. schema validation errors)",
    )


class ErrorResponse(BaseModel):
    """Root error response container."""

    error: ErrorEnvelope
