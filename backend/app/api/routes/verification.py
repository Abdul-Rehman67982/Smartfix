"""Worker verification submission and administrator-only review endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_csrf
from app.api.dependencies.roles import require_admin, require_worker
from app.db.session import get_db
from app.models import ProfessionalVerificationStatus, User
from app.schemas.verification import (
    AdminVerificationDetail,
    AdminVerificationQueueItem,
    ProfessionalVerificationDecision,
    VerificationDocumentType,
    WorkerVerificationStatusRead,
)
from app.services import verification

router = APIRouter(tags=["professional verification"])


@router.get(
    "/workers/me/verification",
    response_model=WorkerVerificationStatusRead,
)
def get_my_verification_status(
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> WorkerVerificationStatusRead:
    return verification.get_worker_verification_status(session, user)


@router.post(
    "/workers/me/verification",
    response_model=WorkerVerificationStatusRead,
    dependencies=[Depends(require_csrf)],
)
async def submit_my_verification(
    document_types: Annotated[list[VerificationDocumentType], Form()],
    documents: Annotated[list[UploadFile], File()],
    session: Session = Depends(get_db),
    user: User = Depends(require_worker),
) -> WorkerVerificationStatusRead:
    return await verification.submit_worker_verification(
        session,
        user,
        documents,
        document_types,
    )


@router.get(
    "/admin/verifications",
    response_model=list[AdminVerificationQueueItem],
)
def list_verification_queue(
    status: ProfessionalVerificationStatus = Query(
        default=ProfessionalVerificationStatus.PENDING,
    ),
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    session: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[AdminVerificationQueueItem]:
    return verification.list_verification_queue(
        session,
        status=status,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/admin/verifications/{worker_id}",
    response_model=AdminVerificationDetail,
)
def get_verification_detail(
    worker_id: uuid.UUID,
    session: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> AdminVerificationDetail:
    return verification.get_admin_verification_detail(session, worker_id)


@router.patch(
    "/admin/verifications/{worker_id}",
    response_model=WorkerVerificationStatusRead,
    dependencies=[Depends(require_csrf)],
)
def decide_verification(
    worker_id: uuid.UUID,
    data: ProfessionalVerificationDecision,
    session: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> WorkerVerificationStatusRead:
    return verification.decide_professional_verification(
        session,
        admin,
        worker_id,
        data,
    )


@router.get("/admin/verifications/{worker_id}/documents/{document_id}")
def download_verification_document(
    worker_id: uuid.UUID,
    document_id: uuid.UUID,
    session: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> FileResponse:
    path, content_type = verification.get_admin_verification_document(
        session,
        worker_id,
        document_id,
    )
    return FileResponse(
        path,
        media_type=content_type,
        filename=path.name,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
        },
    )
