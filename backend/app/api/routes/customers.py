"""Customer registration and CRUD endpoints."""

import uuid

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies.auth import get_current_active_user, require_csrf
from app.api.dependencies.roles import require_customer
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import User
from app.schemas.customer import (
    CustomerPatch,
    CustomerRead,
    CustomerRegister,
    CustomerSelfPatch,
    CustomerUpdate,
)
from app.schemas.marketplace import (
    CustomerAddressCreate,
    CustomerAddressPatch,
    CustomerAddressRead,
)
from app.services import customers
from app.services import auth_service
from app.services import marketplace
from app.services.auth_email import send_verification_email

router = APIRouter(prefix="/customers", tags=["customers"])


@router.post(
    "/register",
    response_model=CustomerRead,
    status_code=status.HTTP_201_CREATED,
)
def register_customer(
    data: CustomerRegister,
    session: Session = Depends(get_db),
) -> CustomerRead:
    """Create a customer account and its customer profile."""
    profile = customers.register_customer(session, data)
    token = auth_service.create_auth_token(session, profile.user_id, "verify_email")
    send_verification_email(str(data.email), token)
    return profile


@router.get("/me", response_model=CustomerRead)
def get_my_customer_profile(
    session: Session = Depends(get_db),
    user: User = Depends(require_customer),
) -> CustomerRead:
    """Return the signed-in customer's own profile."""
    return marketplace.get_my_customer_profile(session, user)


@router.patch(
    "/me",
    response_model=CustomerRead,
    dependencies=[Depends(require_csrf)],
)
def patch_my_customer_profile(
    data: CustomerSelfPatch,
    session: Session = Depends(get_db),
    user: User = Depends(require_customer),
) -> CustomerRead:
    """Update editable fields on the signed-in customer's own profile."""
    return marketplace.patch_my_customer_profile(session, user, data)


@router.get("/me/addresses", response_model=list[CustomerAddressRead])
def list_my_customer_addresses(
    session: Session = Depends(get_db),
    user: User = Depends(require_customer),
) -> list[CustomerAddressRead]:
    """List saved addresses belonging only to the signed-in customer."""
    return marketplace.list_customer_addresses(session, user)


@router.post(
    "/me/addresses",
    response_model=CustomerAddressRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_my_customer_address(
    data: CustomerAddressCreate,
    session: Session = Depends(get_db),
    user: User = Depends(require_customer),
) -> CustomerAddressRead:
    """Save an address for the signed-in customer."""
    return marketplace.create_customer_address(session, user, data)


@router.patch(
    "/me/addresses/{address_id}",
    response_model=CustomerAddressRead,
    dependencies=[Depends(require_csrf)],
)
def patch_my_customer_address(
    address_id: uuid.UUID,
    data: CustomerAddressPatch,
    session: Session = Depends(get_db),
    user: User = Depends(require_customer),
) -> CustomerAddressRead:
    """Update one address only when it belongs to the signed-in customer."""
    return marketplace.patch_customer_address(session, user, address_id, data)


@router.delete(
    "/me/addresses/{address_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def delete_my_customer_address(
    address_id: uuid.UUID,
    session: Session = Depends(get_db),
    user: User = Depends(require_customer),
) -> Response:
    """Delete one address only when it belongs to the signed-in customer."""
    marketplace.delete_customer_address(session, user, address_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{customer_id}",
    response_model=CustomerRead,
)
def get_customer(
    customer_id: uuid.UUID,
    session: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
) -> CustomerRead:
    """Get a customer profile only when the profile belongs to the signed-in customer."""
    return customers.get_customer(session, customer_id, user)


@router.put(
    "/{customer_id}",
    response_model=CustomerRead,
)
def update_customer(
    customer_id: uuid.UUID,
    data: CustomerUpdate,
    session: Session = Depends(get_db),
    user: User = Depends(require_csrf),
) -> CustomerRead:
    """Replace editable fields only on the signed-in customer's profile."""
    return customers.update_customer(session, customer_id, data, user)


@router.patch(
    "/{customer_id}",
    response_model=CustomerRead,
)
def patch_customer(
    customer_id: uuid.UUID,
    data: CustomerPatch,
    session: Session = Depends(get_db),
    user: User = Depends(require_csrf),
) -> CustomerRead:
    """Update only supplied fields on the signed-in customer's profile."""
    return customers.update_customer(session, customer_id, data, user)


@router.delete(
    "/{customer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_customer(
    customer_id: uuid.UUID,
    session: Session = Depends(get_db),
    user: User = Depends(require_csrf),
) -> Response:
    """Delete only the signed-in customer's profile and account."""
    customers.delete_customer(session, customer_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
