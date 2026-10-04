"""Abstract detector and signal processing interfaces for Phase 9 AI Monitoring.

Defines the pluggable BaseMonitoringDetector interface, enabling separation between
the API/service domain and specific sensor/model implementations (e.g. MediaPipe,
WebAssembly face detectors, server-side CV pipelines).
"""

from abc import ABC, abstractmethod

from backend.app.schemas.monitoring import ObservationSignalCreate


class BaseMonitoringDetector(ABC):
    """Abstract interface for all observational signal detectors."""

    @property
    @abstractmethod
    def detector_name(self) -> str:
        """Unique identifier of the detector implementation."""
        pass

    @abstractmethod
    def process_signal(
        self, signal: ObservationSignalCreate
    ) -> ObservationSignalCreate | None:
        """Validate, normalize, and enrich a raw telemetry observation signal.

        Returns the normalized signal, or None if the signal is rejected or filtered.
        """
        pass

    @abstractmethod
    def is_supported(self, signal_type: str) -> bool:
        """Check whether this detector processes the given signal type."""
        pass
