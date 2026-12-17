"""service request workflow

Revision ID: f31c4ae28b70
Revises: e8f863905b4a
Create Date: 2026-11-09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f31c4ae28b70"
down_revision: Union[str, None] = "e8f863905b4a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create service request, image, and worker rejection tables."""
    op.create_table(
        "service_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("worker_id", sa.Uuid(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("audio_storage_key", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'cancelled')",
            name="ck_service_requests_status",
        ),
        sa.CheckConstraint(
            "(status = 'accepted' AND worker_id IS NOT NULL) OR "
            "(status != 'accepted' AND worker_id IS NULL)",
            name="ck_service_requests_accepted_worker",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customer_profiles.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["worker_profiles.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_service_requests_customer_created",
        "service_requests",
        ["customer_id", "created_at"],
    )
    op.create_index(
        "ix_service_requests_status_created",
        "service_requests",
        ["status", "created_at"],
    )
    op.create_index(
        "ix_service_requests_worker_created",
        "service_requests",
        ["worker_id", "created_at"],
    )
    op.create_table(
        "request_images",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("file_size > 0", name="ck_request_images_file_size"),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["service_requests.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key", name="uq_request_images_storage_key"),
    )
    op.create_index(
        "ix_request_images_request_created",
        "request_images",
        ["request_id", "created_at"],
    )
    op.create_table(
        "request_rejections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("worker_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["service_requests.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["worker_profiles.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "request_id",
            "worker_id",
            name="uq_request_rejections_request_worker",
        ),
    )
    op.create_index(
        "ix_request_rejections_worker",
        "request_rejections",
        ["worker_id"],
    )


def downgrade() -> None:
    """Remove the service request workflow tables and their indexes."""
    op.drop_index("ix_request_rejections_worker", table_name="request_rejections")
    op.drop_table("request_rejections")
    op.drop_index("ix_request_images_request_created", table_name="request_images")
    op.drop_table("request_images")
    op.drop_index(
        "ix_service_requests_worker_created",
        table_name="service_requests",
    )
    op.drop_index(
        "ix_service_requests_status_created",
        table_name="service_requests",
    )
    op.drop_index(
        "ix_service_requests_customer_created",
        table_name="service_requests",
    )
    op.drop_table("service_requests")
