"""One-to-one customer and worker profile models."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import User
from app.models.verification import ProfessionalVerificationStatus


class CustomerProfile(Base):
    """Store contact and address details linked to one customer account."""

    __tablename__ = "customer_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped[User] = relationship(back_populates="customer_profile")


class WorkerProfile(Base):
    """Store worker skills, experience, service areas, and availability."""

    __tablename__ = "worker_profiles"
    __table_args__ = (
        CheckConstraint("experience_years >= 0", name="ck_worker_experience_nonnegative"),
        CheckConstraint(
            "provider_type IN ('individual', 'shop')",
            name="ck_worker_profiles_provider_type",
        ),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="ck_worker_profiles_valid_coordinates",
        ),
        CheckConstraint(
            "verification_status IN "
            "('not_submitted', 'pending', 'verified', 'rejected')",
            name="ck_worker_profiles_verification_status",
        ),
        Index("ix_worker_profiles_skills", "skills", postgresql_using="gin"),
        Index("ix_worker_profiles_service_areas", "service_areas", postgresql_using="gin"),
        Index("ix_worker_profiles_location", "latitude", "longitude"),
        Index(
            "ix_worker_profiles_verification_queue",
            "verification_status",
            "verification_submitted_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    skills: Mapped[list[str]] = mapped_column(
        JSON().with_variant(ARRAY(String(100)), "postgresql"),
        nullable=False,
        default=list,
        server_default="'{}'",
    )
    experience_years: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    service_areas: Mapped[list[str]] = mapped_column(
        JSON().with_variant(ARRAY(String(120)), "postgresql"),
        nullable=False,
        default=list,
        server_default="'{}'",
    )
    provider_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="individual",
        server_default="individual",
    )
    business_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    profile_image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    location_city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    latitude: Mapped[float | None] = mapped_column(nullable=True)
    longitude: Mapped[float | None] = mapped_column(nullable=True)
    is_marketplace_listed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    verification_status: Mapped[ProfessionalVerificationStatus] = mapped_column(
        String(20),
        nullable=False,
        default=ProfessionalVerificationStatus.NOT_SUBMITTED,
        server_default=ProfessionalVerificationStatus.NOT_SUBMITTED.value,
    )
    verification_submission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    verification_submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    verification_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    verification_reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verification_review_note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    is_available: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped[User] = relationship(
        back_populates="worker_profile",
        foreign_keys=[user_id],
    )
