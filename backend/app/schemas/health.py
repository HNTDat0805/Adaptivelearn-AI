"""Health, readiness, and API metadata response schemas."""

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    """Liveness probe response."""

    model_config = ConfigDict(extra="ignore")

    status: str = Field(
        default="healthy",
        description="Liveness status indicator",
        examples=["healthy"],
    )
    version: str = Field(
        ...,
        description="Application version",
        examples=["0.1.0"],
    )
    environment: str = Field(
        ...,
        description="Runtime environment name",
        examples=["local", "production"],
    )


class ReadyComponentStatus(BaseModel):
    """Status of an individual subsystem or dependency."""

    model_config = ConfigDict(extra="ignore")

    status: str = Field(
        default="ready",
        description="Subsystem readiness state",
        examples=["ready", "unhealthy", "unavailable", "not_configured"],
    )
    latency_ms: float | None = Field(
        default=None,
        description="Diagnostic response latency in milliseconds",
        examples=[1.25],
    )
    message: str | None = Field(
        default=None,
        description="Optional diagnostic status message",
    )


class ReadyResponse(BaseModel):
    """Readiness probe response."""

    model_config = ConfigDict(extra="ignore")

    status: str = Field(
        default="ready",
        description="Overall application readiness status",
        examples=["ready", "not_ready"],
    )
    version: str = Field(
        ...,
        description="Application version",
    )
    environment: str = Field(
        ...,
        description="Runtime environment name",
    )
    components: dict[str, ReadyComponentStatus] = Field(
        default_factory=dict,
        description="Status breakdown of application components",
    )


class RootResponse(BaseModel):
    """API v1 root information and discovery metadata."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(
        ...,
        description="Application service name",
        examples=["AdaptiveLearn AI"],
    )
    version: str = Field(
        ...,
        description="API version",
        examples=["0.1.0"],
    )
    environment: str = Field(
        ...,
        description="Runtime environment",
    )
    status: str = Field(
        default="operational",
        description="Service operational status",
    )
    docs_url: str | None = Field(
        default=None,
        description="Relative link to interactive API documentation",
    )
