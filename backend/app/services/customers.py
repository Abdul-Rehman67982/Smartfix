"""Customer profile business logic."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.security import hash_password
from app.models import CustomerAddress, CustomerProfile, User, UserRole
from app.schemas.customer import (
    CustomerPatch,
    CustomerRead,
    CustomerRegister,
    CustomerUpdate,
)
from app.services.errors import (
    EmailChangeRequiresVerification,
    ResourceNotFound,
    raise_integrity_error,
)


def register_customer(session: Session, data: CustomerRegister) -> CustomerRead:
    """Create a customer account and return its profile details."""
    email = str(data.email).strip().lower()
    try:
        with session.begin():
            user = User(
                email=email,
                password_hash=hash_password(data.password),
                role=UserRole.CUSTOMER,
                customer_profile=CustomerProfile(
                    full_name=data.full_name.strip(),
                    phone_number=data.phone_number.strip(),
                    address=data.address.strip(),
                    city=data.city.strip(),
                ),
            )
            session.add(user)
            session.flush()
            profile = user.customer_profile
            if profile is None:
                raise RuntimeError("Customer profile was not created.")
            session.add(
                CustomerAddress(
                    customer_id=profile.id,
                    label="Home",
                    address=profile.address,
                    city=profile.city,
                    is_default=True,
                )
            )
            response = CustomerRead.model_validate(profile)
        return response
    except IntegrityError as error:
        raise_integrity_error(error)


def _ensure_customer_owner(
    profile: CustomerProfile,
    user: User,
) -> None:
    """Reject customer profile access unless it belongs to this customer."""
    if user.role != UserRole.CUSTOMER or profile.user_id != user.id:
        raise ResourceNotFound("customer", profile.id)


def get_customer(
    session: Session,
    customer_id: uuid.UUID,
    user: User,
) -> CustomerRead:
    """Load an owned customer profile or return a not-found response."""
    statement = (
        select(CustomerProfile)
        .options(joinedload(CustomerProfile.user))
        .where(CustomerProfile.id == customer_id)
    )
    profile = session.scalar(statement)
    if profile is None:
        raise ResourceNotFound("customer", customer_id)
    _ensure_customer_owner(profile, user)
    return CustomerRead.model_validate(profile)


def update_customer(
    session: Session,
    customer_id: uuid.UUID,
    data: CustomerUpdate | CustomerPatch,
    user: User,
) -> CustomerRead:
    """Apply full or partial updates only to an owned customer profile."""
    try:
        with session.begin():
            profile = session.scalar(
                select(CustomerProfile)
                .options(joinedload(CustomerProfile.user))
                .where(CustomerProfile.id == customer_id)
            )
            if profile is None:
                raise ResourceNotFound("customer", customer_id)
            _ensure_customer_owner(profile, user)

            updates = data.model_dump(exclude_unset=True)
            email = updates.pop("email", None)
            if email is not None and str(email).strip().lower() != profile.user.email:
                raise EmailChangeRequiresVerification()
            for field, value in updates.items():
                setattr(profile, field, value)
            session.flush()
            response = CustomerRead.model_validate(profile)
        return response
    except IntegrityError as error:
        raise_integrity_error(error)


def delete_customer(
    session: Session,
    customer_id: uuid.UUID,
    user: User,
) -> None:
    """Delete only the signed-in customer's account and linked profile."""
    with session.begin():
        profile = session.scalar(
            select(CustomerProfile)
            .options(joinedload(CustomerProfile.user))
            .where(CustomerProfile.id == customer_id)
        )
        if profile is None:
            raise ResourceNotFound("customer", customer_id)
        _ensure_customer_owner(profile, user)
        session.delete(profile.user)
