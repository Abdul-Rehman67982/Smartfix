"""direct professional booking data on service requests

Revision ID: 16d37c0e0a1a
Revises: d4281bf031c2
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "16d37c0e0a1a"
down_revision: Union[str, None] = "d4281bf031c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "service_requests",
        sa.Column("requested_worker_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("service_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("customer_address_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("service_title", sa.String(length=160), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("service_price_minor", sa.Integer(), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("service_currency", sa.String(length=3), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("service_address", sa.Text(), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("service_city", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("service_latitude", sa.Float(), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("service_longitude", sa.Float(), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("preferred_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "service_requests",
        sa.Column("idempotency_key", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_service_requests_requested_worker",
        "service_requests",
        "worker_profiles",
        ["requested_worker_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_service_requests_service",
        "service_requests",
        "worker_services",
        ["service_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_service_requests_customer_address",
        "service_requests",
        "customer_addresses",
        ["customer_address_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_service_requests_booking_details",
        "service_requests",
        "(service_id IS NULL AND requested_worker_id IS NULL "
        "AND customer_address_id IS NULL AND service_address IS NULL "
        "AND service_city IS NULL AND service_latitude IS NULL "
        "AND service_longitude IS NULL AND service_title IS NULL "
        "AND service_price_minor IS NULL AND service_currency IS NULL "
        "AND preferred_at IS NULL) OR "
        "(service_id IS NOT NULL AND requested_worker_id IS NOT NULL "
        "AND service_address IS NOT NULL AND service_city IS NOT NULL "
        "AND service_title IS NOT NULL AND service_price_minor IS NOT NULL "
        "AND service_currency IS NOT NULL AND "
        "((service_latitude IS NULL AND service_longitude IS NULL) OR "
        "(service_latitude BETWEEN -90 AND 90 AND "
        "service_longitude BETWEEN -180 AND 180)))",
    )
    op.create_check_constraint(
        "ck_service_requests_service_price",
        "service_requests",
        "service_price_minor IS NULL OR service_price_minor >= 0",
    )
    op.create_unique_constraint(
        "uq_service_requests_customer_idempotency",
        "service_requests",
        ["customer_id", "idempotency_key"],
    )
    op.create_index(
        "ix_service_requests_requested_worker_status",
        "service_requests",
        ["requested_worker_id", "status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_service_requests_requested_worker_status",
        table_name="service_requests",
    )
    op.drop_constraint(
        "uq_service_requests_customer_idempotency",
        "service_requests",
        type_="unique",
    )
    op.drop_constraint(
        "ck_service_requests_service_price",
        "service_requests",
        type_="check",
    )
    op.drop_constraint(
        "ck_service_requests_booking_details",
        "service_requests",
        type_="check",
    )
    op.drop_constraint(
        "fk_service_requests_customer_address",
        "service_requests",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_service_requests_service",
        "service_requests",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_service_requests_requested_worker",
        "service_requests",
        type_="foreignkey",
    )
    for column in (
        "idempotency_key",
        "preferred_at",
        "service_longitude",
        "service_latitude",
        "service_city",
        "service_address",
        "service_currency",
        "service_price_minor",
        "service_title",
        "customer_address_id",
        "service_id",
        "requested_worker_id",
    ):
        op.drop_column("service_requests", column)
