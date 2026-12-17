"""Service request workflow and private upload storage."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from datetime import datetime, timezone
import uuid

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy import Uuid, exists, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy.sql import Select

from app.core.config import settings
from app.models import (
    CustomerProfile,
    CustomerAddress,
    RequestImage,
    RequestRejection,
    ServiceRequest,
    ServiceRequestStatusHistory,
    ServiceRequestStatus,
    ServiceCategory,
    User,
    UserRole,
    WorkerProfile,
    WorkerService,
)
from app.schemas.requests import (
    AssignedWorkerRead,
    RequestedProfessionalRead,
    RequestedServiceRead,
    RequestImageRead,
    RequestStatusHistoryRead,
    ServiceRequestRead,
)
from app.services.errors import (
    AuthorizationDenied,
    InvalidServiceRequest,
    InvalidUpload,
    RequestConflict,
    ResourceNotFound,
    UploadTooLarge,
)

IMAGE_TYPES = {
    ".gif": ("image/gif", "GIF"),
    ".jpeg": ("image/jpeg", "JPEG"),
    ".jpg": ("image/jpeg", "JPEG"),
    ".png": ("image/png", "PNG"),
    ".webp": ("image/webp", "WEBP"),
}
AUDIO_TYPES = {
    ".flac": {"audio/flac", "audio/x-flac"},
    ".m4a": {"audio/mp4", "audio/x-m4a", "audio/m4a"},
    ".mp3": {"audio/mpeg", "audio/mp3"},
    ".ogg": {"audio/ogg", "application/ogg"},
    ".wav": {"audio/wav", "audio/x-wav", "audio/wave"},
    ".webm": {"audio/webm"},
}


@dataclass(frozen=True)
class ValidatedUpload:
    """Store validated upload bytes and the safe name used on disk."""

    storage_key: str
    content_type: str
    content: bytes


def _image_response(image: RequestImage, request_id: uuid.UUID) -> RequestImageRead:
    """Build the public image details and its private API URL."""
    return RequestImageRead(
        id=image.id,
        content_type=image.content_type,
        file_size=image.file_size,
        created_at=image.created_at,
        url=f"/api/v1/requests/{request_id}/images/{image.id}",
    )


def _request_response(request: ServiceRequest) -> ServiceRequestRead:
    """Convert a database request and its related records to a response."""
    worker = None
    if request.worker is not None:
        worker = AssignedWorkerRead(
            id=request.worker.id,
            full_name=request.worker.full_name,
        )
    requested_professional = None
    if request.requested_worker is not None:
        requested_professional = RequestedProfessionalRead(
            id=request.requested_worker.id,
            display_name=(
                request.requested_worker.business_name
                if request.requested_worker.provider_type == "shop"
                and request.requested_worker.business_name
                else request.requested_worker.full_name
            ),
            provider_type=request.requested_worker.provider_type,
        )
    selected_service = None
    if request.service_id is not None:
        if (
            request.service_title is None
            or request.service_price_minor is None
            or request.service_currency is None
        ):
            raise RuntimeError("The stored booking service snapshot is incomplete.")
        selected_service = RequestedServiceRead(
            id=request.service_id,
            title=request.service_title,
            price_minor=request.service_price_minor,
            currency=request.service_currency,
        )
    return ServiceRequestRead(
        id=request.id,
        description=request.description,
        status=ServiceRequestStatus(request.status),
        created_at=request.created_at,
        updated_at=request.updated_at,
        images=[
            _image_response(image, request.id)
            for image in request.images
        ],
        has_audio=request.audio_storage_key is not None,
        worker=worker,
        requested_professional=requested_professional,
        selected_service=selected_service,
        service_address=request.service_address,
        service_city=request.service_city,
        preferred_at=request.preferred_at,
    )


async def _read_upload(
    upload: UploadFile,
    *,
    field: str,
    max_bytes: int,
) -> bytes:
    """Read an upload in small chunks while enforcing its size limit."""
    content = bytearray()
    while True:
        chunk = await upload.read(min(64 * 1024, max_bytes + 1 - len(content)))
        if not chunk:
            break
        content.extend(chunk)
        if len(content) > max_bytes:
            raise UploadTooLarge(field, max_bytes)
    if not content:
        raise InvalidUpload(field, "Uploaded files cannot be empty.")
    return bytes(content)


async def _validate_image(upload: UploadFile) -> ValidatedUpload:
    """Check an image's extension, content type, size, and actual format."""
    suffix = Path(upload.filename or "").suffix.lower()
    expected = IMAGE_TYPES.get(suffix)
    content_type = (upload.content_type or "").split(";", 1)[0].lower()
    if expected is None or content_type != expected[0]:
        raise InvalidUpload(
            "images",
            "Images must be GIF, JPEG, PNG, or WebP files with a matching content type.",
        )
    content = await _read_upload(
        upload,
        field="images",
        max_bytes=settings.request_image_max_bytes,
    )
    try:
        with Image.open(BytesIO(content)) as image:
            image_format = image.format
            image.verify()
    except (Image.DecompressionBombError, OSError, UnidentifiedImageError, ValueError):
        raise InvalidUpload("images", "An uploaded image is invalid.") from None
    if image_format != expected[1]:
        raise InvalidUpload(
            "images",
            "The image contents do not match the file extension.",
        )
    return ValidatedUpload(
        storage_key=f"{uuid.uuid4().hex}{suffix}",
        content_type=content_type,
        content=content,
    )


def _audio_signature_matches(suffix: str, content: bytes) -> bool:
    """Check that the audio bytes start with the expected format signature."""
    if suffix == ".flac":
        return content.startswith(b"fLaC")
    if suffix == ".m4a":
        return len(content) >= 8 and content[4:8] == b"ftyp"
    if suffix == ".ogg":
        return content.startswith(b"OggS")
    if suffix == ".wav":
        return (
            len(content) >= 12
            and content[:4] == b"RIFF"
            and content[8:12] == b"WAVE"
        )
    if suffix == ".webm":
        return content.startswith(b"\x1a\x45\xdf\xa3")
    if suffix == ".mp3":
        return content.startswith(b"ID3") or (
            len(content) >= 2
            and content[0] == 0xFF
            and content[1] & 0xE0 == 0xE0
        )
    return False


async def _validate_audio(upload: UploadFile) -> ValidatedUpload:
    """Check an audio upload's type, size, and file signature."""
    suffix = Path(upload.filename or "").suffix.lower()
    allowed_types = AUDIO_TYPES.get(suffix)
    content_type = (upload.content_type or "").split(";", 1)[0].lower()
    if allowed_types is None or content_type not in allowed_types:
        raise InvalidUpload(
            "audio",
            "Audio must be MP3, M4A, OGG, WAV, WebM, or FLAC with a matching content type.",
        )
    content = await _read_upload(
        upload,
        field="audio",
        max_bytes=settings.request_audio_max_bytes,
    )
    if not _audio_signature_matches(suffix, content):
        raise InvalidUpload("audio", "The uploaded audio file is invalid.")
    return ValidatedUpload(
        storage_key=f"{uuid.uuid4().hex}{suffix}",
        content_type=content_type,
        content=content,
    )


def _save_upload(
    upload: ValidatedUpload,
    *,
    directory: Path | None = None,
) -> Path:
    """Save validated file bytes under a generated storage name."""
    upload_directory = directory or settings.request_upload_dir
    upload_directory.mkdir(parents=True, exist_ok=True)
    path = upload_directory / upload.storage_key
    path.write_bytes(upload.content)
    return path


def _request_statement() -> Select[tuple[ServiceRequest]]:
    """Load requests together with worker and image data for responses."""
    return select(ServiceRequest).options(
        joinedload(ServiceRequest.worker),
        joinedload(ServiceRequest.requested_worker),
        selectinload(ServiceRequest.images),
    )


def _customer_profile_id(session: Session, user_id: uuid.UUID) -> uuid.UUID:
    """Find a user's customer profile or deny customer-only access."""
    profile_id = session.scalar(
        select(CustomerProfile.id).where(CustomerProfile.user_id == user_id)
    )
    if profile_id is None:
        raise AuthorizationDenied()
    return profile_id


def _worker_profile(session: Session, user_id: uuid.UUID) -> WorkerProfile:
    """Find a user's worker profile or deny worker-only access."""
    profile = session.scalar(
        select(WorkerProfile).where(WorkerProfile.user_id == user_id)
    )
    if profile is None:
        raise AuthorizationDenied()
    return profile


def _get_request(
    session: Session,
    request_id: uuid.UUID,
) -> ServiceRequest:
    """Load a request with response data or raise a not-found error."""
    request = session.scalar(
        _request_statement().where(ServiceRequest.id == request_id)
    )
    if request is None:
        raise ResourceNotFound("service request", request_id)
    return request


def _transition_lifecycle_status(
    session: Session,
    request_id: uuid.UUID,
    actor: User,
    *,
    previous_status: ServiceRequestStatus,
    new_status: ServiceRequestStatus,
    worker_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
) -> ServiceRequestRead:
    """Lock and atomically update one lifecycle transition with its history."""
    request = session.execute(
        select(ServiceRequest)
        .where(ServiceRequest.id == request_id)
        .with_for_update()
    ).scalar_one_or_none()
    if request is None:
        raise ResourceNotFound("service request", request_id)
    if worker_id is not None and request.worker_id != worker_id:
        raise ResourceNotFound("service request", request_id)
    if customer_id is not None and request.customer_id != customer_id:
        raise ResourceNotFound("service request", request_id)
    if request.status != previous_status:
        raise RequestConflict(
            f"The request must be {previous_status.value} before it can "
            f"move to {new_status.value}."
        )

    request.status = new_status
    request.updated_at = func.now()
    session.add(
        ServiceRequestStatusHistory(
            request_id=request.id,
            previous_status=previous_status,
            new_status=new_status,
            changed_by_user_id=actor.id,
            created_at=datetime.now(timezone.utc),
        )
    )
    session.flush()
    return _request_response(_get_request(session, request_id))


def _ensure_can_view(
    session: Session,
    request: ServiceRequest,
    user: User,
) -> None:
    """Allow customers and workers to view only requests available to them."""
    if user.role == UserRole.CUSTOMER:
        customer_id = _customer_profile_id(session, user.id)
        if request.customer_id != customer_id:
            raise ResourceNotFound("service request", request.id)
        return

    if user.role == UserRole.WORKER:
        worker = _worker_profile(session, user.id)
        assigned_to_worker = (
            request.worker_id == worker.id
            and request.status in {
                ServiceRequestStatus.ACCEPTED,
                ServiceRequestStatus.IN_PROGRESS,
                ServiceRequestStatus.COMPLETION_SUBMITTED,
                ServiceRequestStatus.COMPLETED,
            }
        )
        available_to_worker = (
            request.status == ServiceRequestStatus.PENDING
            and worker.is_available
            and (
                request.requested_worker_id is None
                or request.requested_worker_id == worker.id
            )
            and not session.scalar(
                select(
                    exists().where(
                        RequestRejection.request_id == request.id,
                        RequestRejection.worker_id == worker.id,
                    )
                )
            )
        )
        if assigned_to_worker or available_to_worker:
            return
    raise ResourceNotFound("service request", request.id)


async def create_request(
    session: Session,
    user: User,
    description: str,
    image_uploads: list[UploadFile],
    audio_upload: UploadFile | None,
    *,
    requested_professional_id: uuid.UUID | None = None,
    service_id: uuid.UUID | None = None,
    address_id: uuid.UUID | None = None,
    preferred_at: datetime | None = None,
    idempotency_key: uuid.UUID | None = None,
) -> ServiceRequestRead:
    """Create a general request or an idempotent request for a selected professional."""
    if len(image_uploads) > settings.request_max_images:
        raise InvalidServiceRequest(
            "images",
            f"A request can include at most {settings.request_max_images} images.",
        )
    cleaned_description = description.strip()
    if not cleaned_description:
        raise InvalidServiceRequest(
            "description",
            "A problem description is required.",
        )
    booking_fields = (
        requested_professional_id,
        service_id,
        address_id,
    )
    is_direct_booking = all(value is not None for value in booking_fields)
    if any(value is not None for value in booking_fields) and not is_direct_booking:
        raise InvalidServiceRequest(
            "booking",
            "A professional, service, and saved address must be selected together.",
        )
    if is_direct_booking and idempotency_key is None:
        raise InvalidServiceRequest(
            "Idempotency-Key",
            "Direct bookings require an idempotency key.",
        )
    if preferred_at is not None:
        if not is_direct_booking:
            raise InvalidServiceRequest(
                "preferred_at",
                "A preferred time is only available for a direct professional booking.",
            )
        if preferred_at.tzinfo is None or preferred_at.utcoffset() is None:
            raise InvalidServiceRequest(
                "preferred_at",
                "The preferred time must include a timezone.",
            )
        if preferred_at <= datetime.now(timezone.utc):
            raise InvalidServiceRequest(
                "preferred_at",
                "Choose a future preferred service time.",
            )

    images = [await _validate_image(upload) for upload in image_uploads]
    audio = await _validate_audio(audio_upload) if audio_upload is not None else None
    stored_paths: list[Path] = []
    try:
        with session.begin():
            customer_id = _customer_profile_id(session, user.id)
            if idempotency_key is not None:
                existing = session.scalar(
                    _request_statement().where(
                        ServiceRequest.customer_id == customer_id,
                        ServiceRequest.idempotency_key == idempotency_key,
                    )
                )
                if existing is not None:
                    return _request_response(existing)

            requested_worker = None
            selected_service = None
            customer_address = None
            if is_direct_booking:
                assert (
                    requested_professional_id is not None
                    and service_id is not None
                    and address_id is not None
                )
                requested_worker = session.scalar(
                    select(WorkerProfile)
                    .join(User, User.id == WorkerProfile.user_id)
                    .where(
                        WorkerProfile.id == requested_professional_id,
                        WorkerProfile.is_marketplace_listed.is_(True),
                        WorkerProfile.is_available.is_(True),
                        User.is_active.is_(True),
                        User.is_verified.is_(True),
                    )
                    .with_for_update(of=WorkerProfile)
                )
                if requested_worker is None:
                    raise ResourceNotFound(
                        "professional",
                        requested_professional_id,
                    )
                selected_service = session.scalar(
                    select(WorkerService)
                    .join(
                        ServiceCategory,
                        ServiceCategory.id == WorkerService.category_id,
                    )
                    .where(
                        WorkerService.id == service_id,
                        WorkerService.worker_id == requested_worker.id,
                        WorkerService.is_active.is_(True),
                        ServiceCategory.is_active.is_(True),
                    )
                    .with_for_update(of=WorkerService)
                )
                if selected_service is None:
                    raise InvalidServiceRequest(
                        "service_id",
                        "Select an active service offered by this professional.",
                    )
                customer_address = session.scalar(
                    select(CustomerAddress)
                    .where(
                        CustomerAddress.id == address_id,
                        CustomerAddress.customer_id == customer_id,
                    )
                    .with_for_update()
                )
                if customer_address is None:
                    raise ResourceNotFound("customer address", address_id)
                supported_cities = {
                    city.strip().casefold()
                    for city in [
                        *(requested_worker.service_areas or []),
                        requested_worker.location_city or "",
                    ]
                    if city.strip()
                }
                if customer_address.city.strip().casefold() not in supported_cities:
                    raise InvalidServiceRequest(
                        "address_id",
                        "This professional does not serve the selected address city.",
                    )

            stored_paths.extend(_save_upload(upload) for upload in images)
            if audio is not None:
                stored_paths.append(_save_upload(audio))

            request = ServiceRequest(
                customer_id=customer_id,
                description=cleaned_description,
                status=ServiceRequestStatus.PENDING,
                audio_storage_key=audio.storage_key if audio else None,
                requested_worker_id=(
                    requested_worker.id if requested_worker is not None else None
                ),
                service_id=selected_service.id if selected_service is not None else None,
                customer_address_id=(
                    customer_address.id if customer_address is not None else None
                ),
                service_title=(
                    selected_service.title if selected_service is not None else None
                ),
                service_price_minor=(
                    selected_service.price_minor
                    if selected_service is not None
                    else None
                ),
                service_currency=(
                    selected_service.currency
                    if selected_service is not None
                    else None
                ),
                service_address=(
                    customer_address.address
                    if customer_address is not None
                    else None
                ),
                service_city=(
                    customer_address.city if customer_address is not None else None
                ),
                service_latitude=(
                    customer_address.latitude
                    if customer_address is not None
                    else None
                ),
                service_longitude=(
                    customer_address.longitude
                    if customer_address is not None
                    else None
                ),
                preferred_at=preferred_at,
                idempotency_key=idempotency_key,
                images=[
                    RequestImage(
                        storage_key=image.storage_key,
                        content_type=image.content_type,
                        file_size=len(image.content),
                    )
                    for image in images
                ],
            )
            try:
                with session.begin_nested():
                    session.add(request)
                    session.flush()
            except IntegrityError:
                if idempotency_key is None:
                    raise
                existing = session.scalar(
                    _request_statement().where(
                        ServiceRequest.customer_id == customer_id,
                        ServiceRequest.idempotency_key == idempotency_key,
                    )
                )
                if existing is None:
                    raise
                for path in stored_paths:
                    try:
                        path.unlink()
                    except FileNotFoundError:
                        pass
                stored_paths.clear()
                return _request_response(existing)

            session.add(
                ServiceRequestStatusHistory(
                    request_id=request.id,
                    previous_status=None,
                    new_status=ServiceRequestStatus.PENDING,
                    changed_by_user_id=user.id,
                    created_at=datetime.now(timezone.utc),
                )
            )
            session.flush()
            response = _request_response(request)
        return response
    except Exception:
        for path in stored_paths:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
        raise


def list_customer_requests(
    session: Session,
    user: User,
) -> list[ServiceRequestRead]:
    """Return the signed-in customer's requests, newest first."""
    customer_id = _customer_profile_id(session, user.id)
    requests = session.scalars(
        _request_statement()
        .where(ServiceRequest.customer_id == customer_id)
        .order_by(ServiceRequest.created_at.desc())
    ).unique().all()
    return [_request_response(request) for request in requests]


def get_request(
    session: Session,
    user: User,
    request_id: uuid.UUID,
) -> ServiceRequestRead:
    """Return a request only after checking the user's viewing permissions."""
    request = _get_request(session, request_id)
    _ensure_can_view(session, request, user)
    return _request_response(request)


def get_request_history(
    session: Session,
    user: User,
    request_id: uuid.UUID,
) -> list[RequestStatusHistoryRead]:
    """Return chronological lifecycle history for an authorized request."""
    request = _get_request(session, request_id)
    _ensure_can_view(session, request, user)

    history = session.scalars(
        select(ServiceRequestStatusHistory)
        .where(ServiceRequestStatusHistory.request_id == request_id)
        .order_by(
            ServiceRequestStatusHistory.created_at.asc(),
            ServiceRequestStatusHistory.id.asc(),
        )
    ).all()
    return [
        RequestStatusHistoryRead(
            id=item.id,
            request_id=item.request_id,
            previous_status=(
                ServiceRequestStatus(item.previous_status)
                if item.previous_status is not None
                else None
            ),
            new_status=ServiceRequestStatus(item.new_status),
            changed_by_user_id=item.changed_by_user_id,
            created_at=item.created_at,
        )
        for item in history
    ]


def get_request_image(
    session: Session,
    user: User,
    request_id: uuid.UUID,
    image_id: uuid.UUID,
) -> tuple[Path, str]:
    """Find a request image and verify access before returning its file path."""
    request = _get_request(session, request_id)
    _ensure_can_view(session, request, user)
    image = next(
        (item for item in request.images if item.id == image_id),
        None,
    )
    if image is None:
        raise ResourceNotFound("request image", image_id)
    path = settings.request_upload_dir / image.storage_key
    if not path.is_file():
        raise ResourceNotFound("request image", image_id)
    return path, image.content_type


def cancel_request(
    session: Session,
    user: User,
    request_id: uuid.UUID,
) -> ServiceRequestRead:
    """Cancel an owned pending request or report why it cannot be cancelled."""
    if user.role != UserRole.CUSTOMER:
        raise AuthorizationDenied()
    with session.begin():
        customer_id = _customer_profile_id(session, user.id)
        result = session.execute(
            update(ServiceRequest)
            .where(
                ServiceRequest.id == request_id,
                ServiceRequest.customer_id == customer_id,
                ServiceRequest.status == ServiceRequestStatus.PENDING,
            )
            .values(
                status=ServiceRequestStatus.CANCELLED,
                updated_at=func.now(),
            )
        )
        if result.rowcount != 1:
            request = session.scalar(
                select(ServiceRequest).where(ServiceRequest.id == request_id)
            )
            if request is None or request.customer_id != customer_id:
                raise ResourceNotFound("service request", request_id)
            raise RequestConflict("Only pending requests can be cancelled.")
        request = _get_request(session, request_id)
        session.add(
            ServiceRequestStatusHistory(
                request_id=request.id,
                previous_status=ServiceRequestStatus.PENDING,
                new_status=ServiceRequestStatus.CANCELLED,
                changed_by_user_id=user.id,
                created_at=datetime.now(timezone.utc),
            )
        )
        session.flush()
        response = _request_response(request)
    return response


def list_available_requests(
    session: Session,
    user: User,
) -> list[ServiceRequestRead]:
    """List pending requests not previously rejected by this available worker."""
    worker = _worker_profile(session, user.id)
    if not worker.is_available:
        return []
    rejected_by_worker = exists().where(
        RequestRejection.request_id == ServiceRequest.id,
        RequestRejection.worker_id == worker.id,
    )
    requests = session.scalars(
        _request_statement()
        .where(
            ServiceRequest.status == ServiceRequestStatus.PENDING,
            or_(
                ServiceRequest.requested_worker_id.is_(None),
                ServiceRequest.requested_worker_id == worker.id,
            ),
            ~rejected_by_worker,
        )
        .order_by(ServiceRequest.created_at.desc())
    ).unique().all()
    return [_request_response(request) for request in requests]


def list_worker_requests(
    session: Session,
    user: User,
) -> list[ServiceRequestRead]:
    """Return accepted requests assigned to the signed-in worker."""
    worker = _worker_profile(session, user.id)
    requests = session.scalars(
        _request_statement()
        .where(
            ServiceRequest.worker_id == worker.id,
            ServiceRequest.status.in_(
                (
                    ServiceRequestStatus.ACCEPTED,
                    ServiceRequestStatus.IN_PROGRESS,
                    ServiceRequestStatus.COMPLETION_SUBMITTED,
                    ServiceRequestStatus.COMPLETED,
                )
            ),
        )
        .order_by(ServiceRequest.created_at.desc())
    ).unique().all()
    return [_request_response(request) for request in requests]


def accept_request(
    session: Session,
    user: User,
    request_id: uuid.UUID,
) -> ServiceRequestRead:
    """Atomically assign an available pending request to the signed-in worker."""
    if user.role != UserRole.WORKER:
        raise AuthorizationDenied()
    with session.begin():
        worker = _worker_profile(session, user.id)
        if not worker.is_available:
            raise AuthorizationDenied()
        rejected_by_worker = exists().where(
            RequestRejection.request_id == ServiceRequest.id,
            RequestRejection.worker_id == worker.id,
        )
        result = session.execute(
            update(ServiceRequest)
            .where(
                ServiceRequest.id == request_id,
                ServiceRequest.status == ServiceRequestStatus.PENDING,
                ServiceRequest.worker_id.is_(None),
                or_(
                    ServiceRequest.requested_worker_id.is_(None),
                    ServiceRequest.requested_worker_id == worker.id,
                ),
                ~rejected_by_worker,
            )
            .values(
                worker_id=worker.id,
                status=ServiceRequestStatus.ACCEPTED,
                updated_at=func.now(),
            )
        )
        if result.rowcount != 1:
            failed_request = session.get(ServiceRequest, request_id)
            if failed_request is None:
                raise ResourceNotFound("service request", request_id)
            if (
                failed_request.requested_worker_id is not None
                and failed_request.requested_worker_id != worker.id
            ):
                raise ResourceNotFound("service request", request_id)
            raise RequestConflict()
        request = _get_request(session, request_id)
        session.add(
            ServiceRequestStatusHistory(
                request_id=request.id,
                previous_status=ServiceRequestStatus.PENDING,
                new_status=ServiceRequestStatus.ACCEPTED,
                changed_by_user_id=user.id,
                created_at=datetime.now(timezone.utc),
            )
        )
        session.flush()
        response = _request_response(request)
    return response


def start_request(
    session: Session,
    user: User,
    request_id: uuid.UUID,
) -> ServiceRequestRead:
    """Move an accepted request to in progress for its assigned worker."""
    if user.role != UserRole.WORKER:
        raise AuthorizationDenied()
    with session.begin():
        worker = _worker_profile(session, user.id)
        response = _transition_lifecycle_status(
            session,
            request_id,
            user,
            previous_status=ServiceRequestStatus.ACCEPTED,
            new_status=ServiceRequestStatus.IN_PROGRESS,
            worker_id=worker.id,
        )
    return response


def submit_request_completion(
    session: Session,
    user: User,
    request_id: uuid.UUID,
) -> ServiceRequestRead:
    """Submit completion for an in-progress request assigned to this worker."""
    if user.role != UserRole.WORKER:
        raise AuthorizationDenied()
    with session.begin():
        worker = _worker_profile(session, user.id)
        response = _transition_lifecycle_status(
            session,
            request_id,
            user,
            previous_status=ServiceRequestStatus.IN_PROGRESS,
            new_status=ServiceRequestStatus.COMPLETION_SUBMITTED,
            worker_id=worker.id,
        )
    return response


def confirm_request_completion(
    session: Session,
    user: User,
    request_id: uuid.UUID,
) -> ServiceRequestRead:
    """Confirm completion for a request owned by this customer."""
    if user.role != UserRole.CUSTOMER:
        raise AuthorizationDenied()
    with session.begin():
        customer_id = _customer_profile_id(session, user.id)
        response = _transition_lifecycle_status(
            session,
            request_id,
            user,
            previous_status=ServiceRequestStatus.COMPLETION_SUBMITTED,
            new_status=ServiceRequestStatus.COMPLETED,
            customer_id=customer_id,
        )
    return response


def reject_request(
    session: Session,
    user: User,
    request_id: uuid.UUID,
) -> ServiceRequestRead:
    """Record a worker's rejection without changing the request's status."""
    if user.role != UserRole.WORKER:
        raise AuthorizationDenied()
    with session.begin():
        worker = _worker_profile(session, user.id)
        request_state = session.execute(
            select(
                ServiceRequest.id,
                ServiceRequest.status,
                ServiceRequest.requested_worker_id,
            )
            .where(ServiceRequest.id == request_id)
            .with_for_update()
        ).one_or_none()
        if request_state is None:
            raise ResourceNotFound("service request", request_id)
        if request_state.status != ServiceRequestStatus.PENDING:
            raise RequestConflict()
        if (
            request_state.requested_worker_id is not None
            and request_state.requested_worker_id != worker.id
        ):
            raise ResourceNotFound("service request", request_id)
        dialect_name = session.get_bind().dialect.name
        insert_statement = (
            postgresql_insert(RequestRejection)
            if dialect_name == "postgresql"
            else sqlite_insert(RequestRejection)
        )
        statement = (
            insert_statement
            .from_select(
                ["request_id", "worker_id"],
                select(
                    ServiceRequest.id,
                    literal(worker.id, type_=Uuid(as_uuid=True)),
                ).where(
                    ServiceRequest.id == request_id,
                    ServiceRequest.status == ServiceRequestStatus.PENDING,
                ),
            )
            .on_conflict_do_nothing(
                index_elements=["request_id", "worker_id"],
            )
        )
        result = session.execute(statement)
        if result.rowcount == 0:
            request = session.get(ServiceRequest, request_id)
            if request is None:
                raise ResourceNotFound("service request", request_id)
            already_rejected = session.scalar(
                select(
                    exists().where(
                        RequestRejection.request_id == request_id,
                        RequestRejection.worker_id == worker.id,
                    )
                )
            )
            if (
                request.status != ServiceRequestStatus.PENDING
                or not already_rejected
            ):
                raise RequestConflict()
        request = _get_request(session, request_id)
        response = _request_response(request)
    return response
