"""Worker profile business logic."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.security import hash_password
from app.models import (
    ProfessionalVerificationStatus,
    User,
    UserRole,
    WorkerProfile,
    WorkerVerificationHistory,
)
from app.schemas.worker import WorkerRead, WorkerRegister, WorkerUpdate
from app.services.errors import (
    EmailChangeRequiresVerification,
    ResourceNotFound,
    raise_integrity_error,
)


def register_worker(session: Session, data: WorkerRegister) -> WorkerRead:
    """Create a worker account and return its profile details."""
    email = str(data.email).strip().lower()
    try:
        with session.begin():
            user = User(
                email=email,
                password_hash=hash_password(data.password),
                role=UserRole.WORKER,
                worker_profile=WorkerProfile(
                    full_name=data.full_name.strip(),
                    phone_number=data.phone_number.strip(),
                    bio=data.bio.strip() if data.bio else None,
                    skills=[skill.strip() for skill in data.skills],
                    experience_years=data.experience_years,
                    service_areas=[area.strip() for area in data.service_areas],
                    is_available=data.is_available,
                ),
            )
            session.add(user)
            session.flush()
            profile = user.worker_profile
            if profile is None:
                raise RuntimeError("Worker profile was not created.")
            session.add(
                WorkerVerificationHistory(
                    worker_id=profile.id,
                    previous_status=None,
                    new_status=ProfessionalVerificationStatus.NOT_SUBMITTED.value,
                    changed_by_user_id=user.id,
                )
            )
            response = WorkerRead.model_validate(profile)
        return response
    except IntegrityError as error:
        raise_integrity_error(error)


def _ensure_worker_owner(
    profile: WorkerProfile,
    user: User,
) -> None:
    """Reject worker profile access unless it belongs to this worker."""
    if user.role != UserRole.WORKER or profile.user_id != user.id:
        raise ResourceNotFound("worker", profile.id)


def get_worker(
    session: Session,
    worker_id: uuid.UUID,
    user: User,
) -> WorkerRead:
    """Load an owned worker profile or return a not-found response."""
    statement = (
        select(WorkerProfile)
        .options(joinedload(WorkerProfile.user))
        .where(WorkerProfile.id == worker_id)
    )
    profile = session.scalar(statement)
    if profile is None:
        raise ResourceNotFound("worker", worker_id)
    _ensure_worker_owner(profile, user)
    return WorkerRead.model_validate(profile)


def update_worker(
    session: Session,
    worker_id: uuid.UUID,
    data: WorkerUpdate,
    user: User,
) -> WorkerRead:
    """Save editable fields only on an owned worker profile."""
    try:
        with session.begin():
            profile = session.scalar(
                select(WorkerProfile)
                .options(joinedload(WorkerProfile.user))
                .where(WorkerProfile.id == worker_id)
            )
            if profile is None:
                raise ResourceNotFound("worker", worker_id)
            _ensure_worker_owner(profile, user)

            if str(data.email).strip().lower() != profile.user.email:
                raise EmailChangeRequiresVerification()
            profile.full_name = data.full_name.strip()
            profile.phone_number = data.phone_number.strip()
            profile.bio = data.bio.strip() if data.bio else None
            profile.skills = [skill.strip() for skill in data.skills]
            profile.experience_years = data.experience_years
            profile.service_areas = [area.strip() for area in data.service_areas]
            profile.is_available = data.is_available
            session.flush()
            response = WorkerRead.model_validate(profile)
        return response
    except IntegrityError as error:
        raise_integrity_error(error)


def delete_worker(
    session: Session,
    worker_id: uuid.UUID,
    user: User,
) -> None:
    """Delete only the signed-in worker's account and linked profile."""
    try:
        with session.begin():
            profile = session.scalar(
                select(WorkerProfile)
                .options(joinedload(WorkerProfile.user))
                .where(WorkerProfile.id == worker_id)
            )
            if profile is None:
                raise ResourceNotFound("worker", worker_id)
            _ensure_worker_owner(profile, user)
            session.delete(profile.user)
    except IntegrityError as error:
        raise_integrity_error(error)
