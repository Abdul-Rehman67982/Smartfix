"""Worker service request discovery and assignment endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_csrf
from app.api.dependencies.roles import require_worker
from app.db.session import get_db
from app.models import User
from app.schemas.requests import ServiceRequestRead
from app.services import requests

router = APIRouter(prefix="/worker/requests", tags=["worker service requests"])


@router.get("", response_model=list[ServiceRequestRead])
def available_service_requests(
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_worker)],
) -> list[ServiceRequestRead]:
    """List pending requests the signed-in worker can still accept."""
    return requests.list_available_requests(session, user)


@router.get("/my", response_model=list[ServiceRequestRead])
def my_assigned_requests(
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_worker)],
) -> list[ServiceRequestRead]:
    """List requests currently assigned to the signed-in worker."""
    return requests.list_worker_requests(session, user)


@router.post(
    "/{request_id}/accept",
    response_model=ServiceRequestRead,
    dependencies=[Depends(require_csrf)],
)
def accept_service_request(
    request_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_worker)],
) -> ServiceRequestRead:
    """Assign a pending request to the signed-in worker."""
    return requests.accept_request(session, user, request_id)


@router.post(
    "/{request_id}/reject",
    response_model=ServiceRequestRead,
    dependencies=[Depends(require_csrf)],
)
def reject_service_request(
    request_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_worker)],
) -> ServiceRequestRead:
    """Hide a pending request from this worker's available request list."""
    return requests.reject_request(session, user, request_id)
