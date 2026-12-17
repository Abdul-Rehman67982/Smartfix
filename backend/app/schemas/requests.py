"""Service request create and response schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.requests import ServiceRequestStatus


class RequestImageRead(BaseModel):
    """Describe an uploaded image without exposing its storage name."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content_type: str
    file_size: int
    created_at: datetime
    url: str


class AssignedWorkerRead(BaseModel):
    """Expose the worker details attached to an accepted request."""

    id: uuid.UUID
    full_name: str


class RequestedProfessionalRead(BaseModel):
    """Expose the customer-selected professional on an incoming request."""

    id: uuid.UUID
    display_name: str
    provider_type: Literal["individual", "shop"]


class RequestedServiceRead(BaseModel):
    """Preserve the selected service and quoted price on a request."""

    id: uuid.UUID
    title: str
    price_minor: int
    currency: str


class RequestStatusHistoryRead(BaseModel):
    """Describe one service request lifecycle history entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_id: uuid.UUID
    previous_status: ServiceRequestStatus | None
    new_status: ServiceRequestStatus
    changed_by_user_id: uuid.UUID | None
    created_at: datetime


class ServiceRequestRead(BaseModel):
    """Shape a service request and its public related details."""

    id: uuid.UUID
    description: str
    status: ServiceRequestStatus
    created_at: datetime
    updated_at: datetime
    images: list[RequestImageRead] = Field(default_factory=list)
    has_audio: bool
    worker: AssignedWorkerRead | None = None
    requested_professional: RequestedProfessionalRead | None = None
    selected_service: RequestedServiceRead | None = None
    service_address: str | None = None
    service_city: str | None = None
    preferred_at: datetime | None = None
