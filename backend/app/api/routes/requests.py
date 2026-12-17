"""Customer service request endpoints and private image delivery."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_active_user, require_csrf
from app.api.dependencies.roles import require_customer, require_worker
from app.db.session import get_db
from app.models import User
from app.schemas.requests import RequestStatusHistoryRead, ServiceRequestRead
from app.schemas.marketplace import ProfessionalReviewCreate, ProfessionalReviewRead
from app.services import requests
from app.services import marketplace

router = APIRouter(prefix="/requests", tags=["service requests"])


@router.post(
    "",
    response_model=ServiceRequestRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_service_request(
    description: Annotated[str, Form(min_length=1, max_length=10_000)],
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_customer)],
    images: Annotated[list[UploadFile] | None, File()] = None,
    audio: Annotated[UploadFile | None, File()] = None,
    requested_professional_id: Annotated[uuid.UUID | None, Form()] = None,
    service_id: Annotated[uuid.UUID | None, Form()] = None,
    address_id: Annotated[uuid.UUID | None, Form()] = None,
    preferred_at: Annotated[datetime | None, Form()] = None,
    idempotency_key: Annotated[
        uuid.UUID | None,
        Header(alias="Idempotency-Key"),
    ] = None,
) -> ServiceRequestRead:
    """Create a general request or book one selected professional and service."""
    return await requests.create_request(
        session,
        user,
        description,
        images or [],
        audio,
        requested_professional_id=requested_professional_id,
        service_id=service_id,
        address_id=address_id,
        preferred_at=preferred_at,
        idempotency_key=idempotency_key,
    )


@router.get("/my", response_model=list[ServiceRequestRead])
def my_service_requests(
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_customer)],
) -> list[ServiceRequestRead]:
    """List service requests created by the signed-in customer."""
    return requests.list_customer_requests(session, user)


@router.post(
    "/{request_id}/review",
    response_model=ProfessionalReviewRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def review_completed_service_request(
    request_id: uuid.UUID,
    data: ProfessionalReviewCreate,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_customer)],
) -> ProfessionalReviewRead:
    """Create one review for a completed request owned by the customer."""
    return marketplace.create_professional_review(
        session,
        user,
        request_id,
        data,
    )


@router.get(
    "/{request_id}/review",
    response_model=ProfessionalReviewRead | None,
)
def get_review_for_service_request(
    request_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_customer)],
) -> ProfessionalReviewRead | None:
    """Return the signed-in customer's review for their own service request."""
    return marketplace.get_customer_review(session, user, request_id)


@router.get("/{request_id}", response_model=ServiceRequestRead)
def get_service_request(
    request_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_active_user)],
) -> ServiceRequestRead:
    """Return one request when the signed-in user is allowed to view it."""
    return requests.get_request(session, user, request_id)


@router.get("/{request_id}/images/{image_id}")
def get_service_request_image(
    request_id: uuid.UUID,
    image_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_active_user)],
) -> FileResponse:
    """Send a private request image after checking the user's access."""
    path, content_type = requests.get_request_image(
        session,
        user,
        request_id,
        image_id,
    )
    return FileResponse(
        path,
        media_type=content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/{request_id}/cancel",
    response_model=ServiceRequestRead,
    dependencies=[Depends(require_csrf)],
)
def cancel_service_request(
    request_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_customer)],
) -> ServiceRequestRead:
    """Cancel one pending request owned by the signed-in customer."""
    return requests.cancel_request(session, user, request_id)


@router.post(
    "/{request_id}/start",
    response_model=ServiceRequestRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
)
def start_service_request(
    request_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_worker)],
) -> ServiceRequestRead:
    """Start an accepted request when this worker is assigned to it."""
    return requests.start_request(session, user, request_id)


@router.post(
    "/{request_id}/submit-completion",
    response_model=ServiceRequestRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
)
def submit_service_request_completion(
    request_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_worker)],
) -> ServiceRequestRead:
    """Submit completion for an in-progress request assigned to this worker."""
    return requests.submit_request_completion(session, user, request_id)


@router.post(
    "/{request_id}/confirm-completion",
    response_model=ServiceRequestRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
)
def confirm_service_request_completion(
    request_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_customer)],
) -> ServiceRequestRead:
    """Confirm completion for a request owned by this customer."""
    return requests.confirm_request_completion(session, user, request_id)


@router.get(
    "/{request_id}/history",
    response_model=list[RequestStatusHistoryRead],
)
def get_service_request_history(
    request_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_active_user)],
) -> list[RequestStatusHistoryRead]:
    """Return chronological lifecycle history for an authorized request."""
    return requests.get_request_history(session, user, request_id)
