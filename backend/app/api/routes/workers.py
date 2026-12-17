"""Worker registration and CRUD endpoints."""

import uuid

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies.auth import get_current_active_user, require_csrf
from app.api.dependencies.roles import require_worker
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import User
from app.schemas.worker import WorkerRead, WorkerRegister, WorkerUpdate
from app.schemas.marketplace import (
    PortfolioItemCreate,
    PortfolioItemRead,
    WorkerMarketplaceProfilePatch,
    WorkerMarketplaceProfileRead,
    WorkerServiceCreate,
    WorkerServicePatch,
    WorkerServiceRead,
)
from app.services import workers
from app.services import marketplace
from app.services import auth_service
from app.services.auth_email import send_verification_email

router = APIRouter(prefix="/workers", tags=["workers"])


@router.post(
    "/register",
    response_model=WorkerRead,
    status_code=status.HTTP_201_CREATED,
)
def register_worker(
    data: WorkerRegister,
    session: Session = Depends(get_db),
) -> WorkerRead:
    """Create a worker account and its worker profile."""
    profile = workers.register_worker(session, data)
    token = auth_service.create_auth_token(session, profile.user_id, "verify_email")
    send_verification_email(str(data.email), token)
    return profile


@router.get("/me/marketplace", response_model=WorkerMarketplaceProfileRead)
def get_my_marketplace_profile(
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> WorkerMarketplaceProfileRead:
    """Return the signed-in worker's own marketplace profile."""
    return marketplace.get_my_worker_marketplace_profile(session, user)


@router.patch(
    "/me/marketplace",
    response_model=WorkerMarketplaceProfileRead,
    dependencies=[Depends(require_csrf)],
)
def patch_my_marketplace_profile(
    data: WorkerMarketplaceProfilePatch,
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> WorkerMarketplaceProfileRead:
    """Update marketplace fields on the signed-in worker's own profile."""
    return marketplace.patch_worker_marketplace_profile(session, user, data)


@router.get("/me/services", response_model=list[WorkerServiceRead])
def list_my_marketplace_services(
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> list[WorkerServiceRead]:
    """List the signed-in worker's own active and inactive services."""
    return marketplace.list_my_worker_services(session, user)


@router.post(
    "/me/services",
    response_model=WorkerServiceRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_my_marketplace_service(
    data: WorkerServiceCreate,
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> WorkerServiceRead:
    """Create a priced service for the signed-in worker."""
    return marketplace.create_worker_service(session, user, data)


@router.patch(
    "/me/services/{service_id}",
    response_model=WorkerServiceRead,
    dependencies=[Depends(require_csrf)],
)
def patch_my_marketplace_service(
    service_id: uuid.UUID,
    data: WorkerServicePatch,
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> WorkerServiceRead:
    """Update a service only when it belongs to the signed-in worker."""
    return marketplace.patch_worker_service(session, user, service_id, data)


@router.delete(
    "/me/services/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def delete_my_marketplace_service(
    service_id: uuid.UUID,
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> Response:
    """Unpublish a service only when it belongs to the signed-in worker."""
    marketplace.delete_worker_service(session, user, service_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/me/portfolio",
    response_model=PortfolioItemRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_my_portfolio_item(
    data: PortfolioItemCreate,
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> PortfolioItemRead:
    """Add an image to the signed-in worker's public portfolio."""
    return marketplace.create_portfolio_item(session, user, data)


@router.delete(
    "/me/portfolio/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def delete_my_portfolio_item(
    item_id: uuid.UUID,
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> Response:
    """Delete a portfolio item only when it belongs to the signed-in worker."""
    marketplace.delete_portfolio_item(session, user, item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{worker_id}",
    response_model=WorkerRead,
)
def get_worker(
    worker_id: uuid.UUID,
    session: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
) -> WorkerRead:
    """Get a worker profile only when it belongs to the signed-in worker."""
    return workers.get_worker(session, worker_id, user)


@router.put(
    "/{worker_id}",
    response_model=WorkerRead,
)
def update_worker(
    worker_id: uuid.UUID,
    data: WorkerUpdate,
    session: Session = Depends(get_db),
    user: User = Depends(require_csrf),
) -> WorkerRead:
    """Replace editable fields only on the signed-in worker's profile."""
    return workers.update_worker(session, worker_id, data, user)


@router.delete(
    "/{worker_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_worker(
    worker_id: uuid.UUID,
    session: Session = Depends(get_db),
    user: User = Depends(require_csrf),
) -> Response:
    """Delete only the signed-in worker's profile and account."""
    workers.delete_worker(session, worker_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
