"""Worker verification submission and restricted review API contracts."""

from datetime import datetime
from typing import Annotated, Literal
import uuid

from pydantic import BaseModel, StringConstraints, model_validator

from app.models.verification import ProfessionalVerificationStatus

VerificationDocumentType = Literal["identity", "business_registration"]


class WorkerVerificationStatusRead(BaseModel):
    status: ProfessionalVerificationStatus
    provider_type: Literal["individual", "shop"]
    submitted_at: datetime | None
    reviewed_at: datetime | None
    review_note: str | None
    document_count: int


class VerificationDocumentRead(BaseModel):
    id: uuid.UUID
    document_type: VerificationDocumentType
    content_type: str
    file_size: int
    created_at: datetime
    download_url: str


class AdminVerificationQueueItem(BaseModel):
    worker_id: uuid.UUID
    display_name: str
    business_name: str | None
    provider_type: Literal["individual", "shop"]
    email: str
    status: ProfessionalVerificationStatus
    submitted_at: datetime | None
    document_count: int


class AdminVerificationDetail(WorkerVerificationStatusRead):
    worker_id: uuid.UUID
    display_name: str
    business_name: str | None
    provider_type: Literal["individual", "shop"]
    email: str
    submission_id: uuid.UUID | None
    documents: list[VerificationDocumentRead]


class ProfessionalVerificationDecision(BaseModel):
    submission_id: uuid.UUID
    status: Literal["verified", "rejected"]
    review_note: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
    ] | None = None

    @model_validator(mode="after")
    def require_rejection_reason(self) -> "ProfessionalVerificationDecision":
        if self.status == "rejected" and not self.review_note:
            raise ValueError("A rejection reason is required.")
        return self
