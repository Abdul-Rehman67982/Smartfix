"""Agent-side worker workflow boundaries; no FastAPI or backend calls."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class WorkerSearchRequest(BaseModel):
    appliance: str | None = None
    service_area: str | None = None
    urgency: Literal["normal", "urgent"] = "normal"


class WorkerIntegrationResult(BaseModel):
    status: str
    message: str
    workers: list[dict] = Field(default_factory=list)
    request_created: bool = False


class WorkerWorkflowTools:
    """Defines future integration operations without fabricating data."""

    def find_workers(self, request: WorkerSearchRequest) -> WorkerIntegrationResult:
        return WorkerIntegrationResult(
            status="pending_backend_integration",
            message=(
                "Worker search is unavailable because SmartFix backend integration "
                "is pending. No workers or availability are being fabricated."
            ),
        )

    def get_worker_details(self, worker_id: str) -> WorkerIntegrationResult:
        return WorkerIntegrationResult(
            status="pending_backend_integration",
            message=(
                "Worker details require backend integration. "
                f"No details were returned for worker ID {worker_id!r}."
            ),
        )

    def confirm_worker(self, worker_id: str) -> WorkerIntegrationResult:
        return WorkerIntegrationResult(
            status="pending_backend_integration",
            message=(
                "Worker confirmation requires backend integration. "
                "No booking or request was created."
            ),
        )

    def create_request(self, request: WorkerSearchRequest) -> WorkerIntegrationResult:
        return WorkerIntegrationResult(
            status="pending_backend_integration",
            message=(
                "Service-request creation requires FastAPI backend integration. "
                "No worker request was created."
            ),
        )
