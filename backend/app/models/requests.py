"""Service request, image, and worker rejection models."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ServiceRequestStatus(str, Enum):
    """Lifecycle states for a customer service request."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    COMPLETION_SUBMITTED = "completion_submitted"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ServiceRequest(Base):
    """Store a customer's issue and its current worker assignment status."""

    __tablename__ = "service_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'accepted', 'in_progress', "
            "'completion_submitted', 'completed', 'cancelled')",
            name="ck_service_requests_status",
        ),
        CheckConstraint(
            "(status = 'pending' AND worker_id IS NULL) OR "
            "(status IN ('accepted', 'in_progress', 'completion_submitted', "
            "'completed') AND worker_id IS NOT NULL) OR "
            "(status = 'cancelled' AND worker_id IS NULL)",
            name="ck_service_requests_worker_assignment",
        ),
        CheckConstraint(
            "(service_id IS NULL AND requested_worker_id IS NULL "
            "AND customer_address_id IS NULL AND service_address IS NULL "
            "AND service_city IS NULL AND service_latitude IS NULL "
            "AND service_longitude IS NULL AND service_title IS NULL "
            "AND service_price_minor IS NULL AND service_currency IS NULL "
            "AND preferred_at IS NULL) OR "
            "(service_id IS NOT NULL AND requested_worker_id IS NOT NULL "
            "AND service_address IS NOT NULL "
            "AND service_city IS NOT NULL AND service_title IS NOT NULL "
            "AND service_price_minor IS NOT NULL AND service_currency IS NOT NULL "
            "AND ((service_latitude IS NULL AND service_longitude IS NULL) OR "
            "(service_latitude BETWEEN -90 AND 90 AND "
            "service_longitude BETWEEN -180 AND 180)))",
            name="ck_service_requests_booking_details",
        ),
        CheckConstraint(
            "service_price_minor IS NULL OR service_price_minor >= 0",
            name="ck_service_requests_service_price",
        ),
        UniqueConstraint(
            "customer_id",
            "idempotency_key",
            name="uq_service_requests_customer_idempotency",
        ),
        Index(
            "ix_service_requests_customer_created",
            "customer_id",
            "created_at",
        ),
        Index(
            "ix_service_requests_status_created",
            "status",
            "created_at",
        ),
        Index(
            "ix_service_requests_worker_created",
            "worker_id",
            "created_at",
        ),
        Index(
            "ix_service_requests_requested_worker_status",
            "requested_worker_id",
            "status",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    worker_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("worker_profiles.id", ondelete="RESTRICT"),
        nullable=True,
    )
    requested_worker_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("worker_profiles.id", ondelete="RESTRICT"),
        nullable=True,
    )
    service_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("worker_services.id", ondelete="RESTRICT"),
        nullable=True,
    )
    customer_address_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_addresses.id", ondelete="SET NULL"),
        nullable=True,
    )
    service_title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    service_price_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    service_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    service_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    service_city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    service_latitude: Mapped[float | None] = mapped_column(nullable=True)
    service_longitude: Mapped[float | None] = mapped_column(nullable=True)
    preferred_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    idempotency_key: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ServiceRequestStatus] = mapped_column(
        String(20),
        nullable=False,
        default=ServiceRequestStatus.PENDING,
        server_default=ServiceRequestStatus.PENDING.value,
    )
    audio_storage_key: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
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

    customer = relationship("CustomerProfile")
    worker = relationship("WorkerProfile", foreign_keys=[worker_id])
    requested_worker = relationship(
        "WorkerProfile",
        foreign_keys=[requested_worker_id],
    )
    selected_service = relationship("WorkerService", foreign_keys=[service_id])
    customer_address = relationship("CustomerAddress")
    images: Mapped[list[RequestImage]] = relationship(
        back_populates="service_request",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="RequestImage.created_at",
    )
    rejections: Mapped[list[RequestRejection]] = relationship(
        back_populates="service_request",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    status_history: Mapped[list[ServiceRequestStatusHistory]] = relationship(
        back_populates="service_request",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ServiceRequestStatusHistory.created_at",
    )


class RequestImage(Base):
    """Store metadata for an image kept outside the database."""

    __tablename__ = "request_images"
    __table_args__ = (
        CheckConstraint("file_size > 0", name="ck_request_images_file_size"),
        Index("ix_request_images_request_created", "request_id", "created_at"),
        UniqueConstraint("storage_key", name="uq_request_images_storage_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    storage_key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    service_request: Mapped[ServiceRequest] = relationship(
        back_populates="images",
    )


class RequestRejection(Base):
    """Record which workers chose not to accept a request."""

    __tablename__ = "request_rejections"
    __table_args__ = (
        UniqueConstraint(
            "request_id",
            "worker_id",
            name="uq_request_rejections_request_worker",
        ),
        Index("ix_request_rejections_worker", "worker_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    worker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("worker_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    service_request: Mapped[ServiceRequest] = relationship(
        back_populates="rejections",
    )


class ServiceRequestStatusHistory(Base):
    """Immutable audit trail for service request lifecycle transitions."""

    __tablename__ = "service_request_status_history"
    __table_args__ = (
        CheckConstraint(
            "previous_status IS NULL OR previous_status IN "
            "('pending', 'accepted', 'in_progress', "
            "'completion_submitted', 'completed', 'cancelled')",
            name="ck_service_request_status_history_previous_status",
        ),
        CheckConstraint(
            "new_status IN ('pending', 'accepted', 'in_progress', "
            "'completion_submitted', 'completed', 'cancelled')",
            name="ck_service_request_status_history_new_status",
        ),
        Index(
            "ix_service_request_status_history_request_created",
            "request_id",
            "created_at",
        ),
        Index(
            "ix_service_request_status_history_changed_by",
            "changed_by_user_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    previous_status: Mapped[ServiceRequestStatus | None] = mapped_column(
        String(20),
        nullable=True,
    )
    new_status: Mapped[ServiceRequestStatus] = mapped_column(
        String(20),
        nullable=False,
    )
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    service_request: Mapped[ServiceRequest] = relationship(
        back_populates="status_history",
    )
    changed_by = relationship("User")
