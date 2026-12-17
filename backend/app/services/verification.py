"""Professional verification submissions, review transitions, and private files."""

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
import uuid

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    ProfessionalVerificationStatus,
    User,
    UserRole,
    WorkerProfile,
    WorkerVerificationDocument,
    WorkerVerificationHistory,
)
from app.schemas.verification import (
    AdminVerificationDetail,
    AdminVerificationQueueItem,
    ProfessionalVerificationDecision,
    VerificationDocumentRead,
    VerificationDocumentType,
    WorkerVerificationStatusRead,
)
from app.services.errors import (
    AuthorizationDenied,
    InvalidServiceRequest,
    InvalidUpload,
    PrivateFileUnavailable,
    RequestConflict,
    ResourceNotFound,
    UploadTooLarge,
)
from app.services.requests import ValidatedUpload, _read_upload, _save_upload

_DOCUMENT_FORMATS = {
    ".jpg": ("image/jpeg", "JPEG"),
    ".jpeg": ("image/jpeg", "JPEG"),
    ".png": ("image/png", "PNG"),
}
_PDF_SIGNATURE = b"%PDF-"


def _worker_profile(
    session: Session,
    user: User,
    *,
    lock: bool = False,
) -> WorkerProfile:
    if user.role != UserRole.WORKER:
        raise AuthorizationDenied()
    statement = select(WorkerProfile).where(WorkerProfile.user_id == user.id)
    if lock:
        statement = statement.with_for_update()
    profile = session.scalar(statement)
    if profile is None:
        raise AuthorizationDenied()
    return profile


def _verification_status(
    profile: WorkerProfile,
    document_count: int,
) -> WorkerVerificationStatusRead:
    return WorkerVerificationStatusRead(
        status=ProfessionalVerificationStatus(profile.verification_status),
        provider_type=profile.provider_type,
        submitted_at=profile.verification_submitted_at,
        reviewed_at=profile.verification_reviewed_at,
        review_note=profile.verification_review_note,
        document_count=document_count,
    )


def get_worker_verification_status(
    session: Session,
    user: User,
) -> WorkerVerificationStatusRead:
    profile = _worker_profile(session, user)
    document_count = 0
    if profile.verification_submission_id is not None:
        document_count = session.scalar(
            select(func.count())
            .select_from(WorkerVerificationDocument)
            .where(
                WorkerVerificationDocument.worker_id == profile.id,
                WorkerVerificationDocument.submission_id
                == profile.verification_submission_id,
            )
        ) or 0
    return _verification_status(profile, int(document_count))


async def _validate_document(
    upload: UploadFile,
) -> ValidatedUpload:
    suffix = Path(upload.filename or "").suffix.lower()
    content_type = (upload.content_type or "").split(";", 1)[0].lower()
    if suffix == ".pdf":
        if content_type != "application/pdf":
            raise InvalidUpload(
                "documents",
                "PDF documents must have a matching application/pdf content type.",
            )
        content = await _read_upload(
            upload,
            field="documents",
            max_bytes=settings.verification_document_max_bytes,
        )
        if not content.startswith(_PDF_SIGNATURE):
            raise InvalidUpload("documents", "The uploaded PDF is invalid.")
    else:
        expected = _DOCUMENT_FORMATS.get(suffix)
        if expected is None or content_type != expected[0]:
            raise InvalidUpload(
                "documents",
                "Verification documents must be PDF, JPEG, or PNG files.",
            )
        content = await _read_upload(
            upload,
            field="documents",
            max_bytes=settings.verification_document_max_bytes,
        )
        try:
            with Image.open(BytesIO(content)) as image:
                image_format = image.format
                image.verify()
        except (
            Image.DecompressionBombError,
            OSError,
            UnidentifiedImageError,
            ValueError,
        ):
            raise InvalidUpload("documents", "An uploaded image is invalid.") from None
        if image_format != expected[1]:
            raise InvalidUpload(
                "documents",
                "The document contents do not match the file extension.",
            )
    return ValidatedUpload(
        storage_key=f"{uuid.uuid4().hex}{suffix}",
        content_type=content_type,
        content=content,
    )


async def submit_worker_verification(
    session: Session,
    user: User,
    documents: list[UploadFile],
    document_types: list[VerificationDocumentType],
) -> WorkerVerificationStatusRead:
    if not documents or len(documents) > settings.verification_document_max_files:
        raise InvalidServiceRequest(
            "documents",
            f"Submit between 1 and {settings.verification_document_max_files} documents.",
        )
    if len(documents) != len(document_types):
        raise InvalidServiceRequest(
            "document_types",
            "Provide one document type for each uploaded file.",
        )
    if "identity" not in document_types:
        raise InvalidServiceRequest(
            "document_types",
            "Submit at least one identity document.",
        )

    validated = [await _validate_document(upload) for upload in documents]
    saved_paths: list[Path] = []
    committed = False
    try:
        with session.begin():
            profile = _worker_profile(session, user, lock=True)
            current_status = ProfessionalVerificationStatus(
                profile.verification_status
            )
            if current_status not in {
                ProfessionalVerificationStatus.NOT_SUBMITTED,
                ProfessionalVerificationStatus.REJECTED,
            }:
                raise RequestConflict(
                    "Verification can only be submitted once or resubmitted after rejection."
                )
            if (
                profile.provider_type == "shop"
                and "business_registration" not in document_types
            ):
                raise InvalidServiceRequest(
                    "document_types",
                    "Shop verification also requires a business registration document.",
                )

            now = datetime.now(timezone.utc)
            submission_id = uuid.uuid4()
            for upload in validated:
                saved_paths.append(
                    _save_upload(
                        upload,
                        directory=settings.verification_upload_dir,
                    )
                )
            profile.verification_status = ProfessionalVerificationStatus.PENDING
            profile.verification_submission_id = submission_id
            profile.verification_submitted_at = now
            profile.verification_reviewed_at = None
            profile.verification_reviewed_by_user_id = None
            profile.verification_review_note = None
            session.add_all(
                WorkerVerificationDocument(
                    worker_id=profile.id,
                    submission_id=submission_id,
                    document_type=document_type,
                    storage_key=upload.storage_key,
                    content_type=upload.content_type,
                    file_size=len(upload.content),
                    uploaded_by_user_id=user.id,
                )
                for document_type, upload in zip(document_types, validated)
            )
            session.add(
                WorkerVerificationHistory(
                    worker_id=profile.id,
                    submission_id=submission_id,
                    previous_status=current_status.value,
                    new_status=ProfessionalVerificationStatus.PENDING.value,
                    changed_by_user_id=user.id,
                    created_at=now,
                )
            )
            session.flush()
            response = _verification_status(profile, len(validated))
        committed = True
        return response
    finally:
        if not committed:
            for path in saved_paths:
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass


def list_verification_queue(
    session: Session,
    *,
    status: ProfessionalVerificationStatus,
    page: int,
    page_size: int,
) -> list[AdminVerificationQueueItem]:
    document_count = (
        select(func.count())
        .select_from(WorkerVerificationDocument)
        .where(
            WorkerVerificationDocument.worker_id == WorkerProfile.id,
            WorkerVerificationDocument.submission_id
            == WorkerProfile.verification_submission_id,
        )
        .scalar_subquery()
    )
    rows = session.execute(
        select(WorkerProfile, User.email, document_count)
        .join(User, User.id == WorkerProfile.user_id)
        .where(WorkerProfile.verification_status == status)
        .order_by(
            WorkerProfile.verification_submitted_at.asc(),
            WorkerProfile.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [
        AdminVerificationQueueItem(
            worker_id=profile.id,
            display_name=profile.full_name,
            business_name=profile.business_name,
            provider_type=profile.provider_type,
            email=email,
            status=ProfessionalVerificationStatus(profile.verification_status),
            submitted_at=profile.verification_submitted_at,
            document_count=int(count),
        )
        for profile, email, count in rows
    ]


def get_admin_verification_detail(
    session: Session,
    worker_id: uuid.UUID,
) -> AdminVerificationDetail:
    row = session.execute(
        select(WorkerProfile, User.email)
        .join(User, User.id == WorkerProfile.user_id)
        .where(WorkerProfile.id == worker_id)
    ).one_or_none()
    if row is None:
        raise ResourceNotFound("professional verification", worker_id)
    profile, email = row
    documents: list[VerificationDocumentRead] = []
    if profile.verification_submission_id is not None:
        records = session.scalars(
            select(WorkerVerificationDocument)
            .where(
                WorkerVerificationDocument.worker_id == profile.id,
                WorkerVerificationDocument.submission_id
                == profile.verification_submission_id,
            )
            .order_by(WorkerVerificationDocument.created_at, WorkerVerificationDocument.id)
        ).all()
        documents = [
            VerificationDocumentRead(
                id=document.id,
                document_type=document.document_type,
                content_type=document.content_type,
                file_size=document.file_size,
                created_at=document.created_at,
                download_url=(
                    f"/api/v1/admin/verifications/{profile.id}/documents/{document.id}"
                ),
            )
            for document in records
        ]
    return AdminVerificationDetail(
        worker_id=profile.id,
        display_name=profile.full_name,
        business_name=profile.business_name,
        provider_type=profile.provider_type,
        email=email,
        status=ProfessionalVerificationStatus(profile.verification_status),
        submitted_at=profile.verification_submitted_at,
        reviewed_at=profile.verification_reviewed_at,
        review_note=profile.verification_review_note,
        document_count=len(documents),
        submission_id=profile.verification_submission_id,
        documents=documents,
    )


def get_admin_verification_document(
    session: Session,
    worker_id: uuid.UUID,
    document_id: uuid.UUID,
) -> tuple[Path, str]:
    document = session.scalar(
        select(WorkerVerificationDocument)
        .join(
            WorkerProfile,
            WorkerProfile.id == WorkerVerificationDocument.worker_id,
        )
        .where(
            WorkerProfile.id == worker_id,
            WorkerVerificationDocument.id == document_id,
            WorkerVerificationDocument.submission_id
            == WorkerProfile.verification_submission_id,
        )
    )
    if document is None:
        raise ResourceNotFound("verification document", document_id)
    path = settings.verification_upload_dir / document.storage_key
    if not path.is_file():
        raise PrivateFileUnavailable()
    return path, document.content_type


def decide_professional_verification(
    session: Session,
    admin: User,
    worker_id: uuid.UUID,
    data: ProfessionalVerificationDecision,
) -> WorkerVerificationStatusRead:
    if admin.role != UserRole.ADMIN:
        raise AuthorizationDenied()
    if data.status == "rejected" and not data.review_note:
        raise InvalidServiceRequest(
            "review_note",
            "A rejection reason is required.",
        )
    with session.begin():
        profile = session.scalar(
            select(WorkerProfile)
            .where(WorkerProfile.id == worker_id)
            .with_for_update()
        )
        if profile is None:
            raise ResourceNotFound("professional verification", worker_id)
        if profile.verification_submission_id != data.submission_id:
            raise RequestConflict(
                "This verification submission has changed. Reload the review details."
            )
        previous_status = ProfessionalVerificationStatus(
            profile.verification_status
        )
        requested_status = ProfessionalVerificationStatus(data.status)
        allowed_transition = (
            previous_status == ProfessionalVerificationStatus.PENDING
            and requested_status
            in {
                ProfessionalVerificationStatus.VERIFIED,
                ProfessionalVerificationStatus.REJECTED,
            }
        ) or (
            previous_status == ProfessionalVerificationStatus.VERIFIED
            and requested_status == ProfessionalVerificationStatus.REJECTED
        )
        if not allowed_transition:
            raise RequestConflict(
                "Only pending submissions can be reviewed; verified status may only be revoked."
            )

        now = datetime.now(timezone.utc)
        profile.verification_status = requested_status
        profile.verification_reviewed_at = now
        profile.verification_reviewed_by_user_id = admin.id
        profile.verification_review_note = (
            data.review_note.strip() if data.review_note else None
        )
        session.add(
            WorkerVerificationHistory(
                worker_id=profile.id,
                submission_id=profile.verification_submission_id,
                previous_status=previous_status.value,
                new_status=requested_status.value,
                changed_by_user_id=admin.id,
                note=profile.verification_review_note,
                created_at=now,
            )
        )
        document_count = session.scalar(
            select(func.count())
            .select_from(WorkerVerificationDocument)
            .where(
                WorkerVerificationDocument.worker_id == profile.id,
                WorkerVerificationDocument.submission_id
                == profile.verification_submission_id,
            )
        ) or 0
        session.flush()
        return _verification_status(profile, int(document_count))
