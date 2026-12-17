"""request lifecycle database foundation

Revision ID: a6c4e1d2f8b0
Revises: f31c4ae28b70
Create Date: 2026-12-12
"""

from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "a6c4e1d2f8b0"
down_revision: Union[str, None] = "f31c4ae28b70"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


LIFECYCLE_STATUSES = (
    "pending",
    "accepted",
    "in_progress",
    "completion_submitted",
    "completed",
    "cancelled",
)


def upgrade() -> None:
    """Expand request statuses and add lifecycle status history."""
    with op.batch_alter_table("service_requests") as batch_op:
        batch_op.drop_constraint(
            "ck_service_requests_status",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_service_requests_accepted_worker",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_service_requests_status",
            "status IN ('pending', 'accepted', 'in_progress', "
            "'completion_submitted', 'completed', 'cancelled')",
        )
        batch_op.create_check_constraint(
            "ck_service_requests_worker_assignment",
            "(status = 'pending' AND worker_id IS NULL) OR "
            "(status IN ('accepted', 'in_progress', 'completion_submitted', "
            "'completed') AND worker_id IS NOT NULL) OR "
            "(status = 'cancelled' AND worker_id IS NULL)",
        )

    op.create_table(
        "service_request_status_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("previous_status", sa.String(length=20), nullable=True),
        sa.Column("new_status", sa.String(length=20), nullable=False),
        sa.Column("changed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "previous_status IS NULL OR previous_status IN "
            "('pending', 'accepted', 'in_progress', "
            "'completion_submitted', 'completed', 'cancelled')",
            name="ck_service_request_status_history_previous_status",
        ),
        sa.CheckConstraint(
            "new_status IN ('pending', 'accepted', 'in_progress', "
            "'completion_submitted', 'completed', 'cancelled')",
            name="ck_service_request_status_history_new_status",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["service_requests.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["changed_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_service_request_status_history_request_created",
        "service_request_status_history",
        ["request_id", "created_at"],
    )
    op.create_index(
        "ix_service_request_status_history_changed_by",
        "service_request_status_history",
        ["changed_by_user_id"],
    )

    service_requests = sa.table(
        "service_requests",
        sa.column("id", sa.Uuid()),
        sa.column("status", sa.String()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    history = sa.table(
        "service_request_status_history",
        sa.column("id", sa.Uuid()),
        sa.column("request_id", sa.Uuid()),
        sa.column("previous_status", sa.String()),
        sa.column("new_status", sa.String()),
        sa.column("changed_by_user_id", sa.Uuid()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )

    connection = op.get_bind()
    existing_requests = connection.execute(
        sa.select(
            service_requests.c.id,
            service_requests.c.status,
            service_requests.c.created_at,
        )
    ).all()
    if existing_requests:
        connection.execute(
            history.insert(),
            [
                {
                    "id": uuid.uuid4(),
                    "request_id": request.id,
                    "previous_status": None,
                    "new_status": request.status,
                    "changed_by_user_id": None,
                    "created_at": request.created_at,
                }
                for request in existing_requests
            ],
        )


def downgrade() -> None:
    """Safely remove history and restore the original status constraints."""
    connection = op.get_bind()
    unsupported_statuses = connection.execute(
        sa.text(
            "SELECT 1 FROM service_requests "
            "WHERE status IN ('in_progress', 'completion_submitted', 'completed') "
            "LIMIT 1"
        )
    ).first()
    if unsupported_statuses is not None:
        raise RuntimeError(
            "Cannot downgrade the lifecycle migration while in-progress or "
            "completion lifecycle statuses exist."
        )

    op.drop_index(
        "ix_service_request_status_history_changed_by",
        table_name="service_request_status_history",
    )
    op.drop_index(
        "ix_service_request_status_history_request_created",
        table_name="service_request_status_history",
    )
    op.drop_table("service_request_status_history")

    with op.batch_alter_table("service_requests") as batch_op:
        batch_op.drop_constraint(
            "ck_service_requests_status",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_service_requests_worker_assignment",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_service_requests_status",
            "status IN ('pending', 'accepted', 'cancelled')",
        )
        batch_op.create_check_constraint(
            "ck_service_requests_accepted_worker",
            "(status = 'accepted' AND worker_id IS NOT NULL) OR "
            "(status != 'accepted' AND worker_id IS NULL)",
        )
