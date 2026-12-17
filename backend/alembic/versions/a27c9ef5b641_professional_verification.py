"""persistent professional verification and restricted review data

Revision ID: a27c9ef5b641
Revises: 16d37c0e0a1a
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a27c9ef5b641"
down_revision: Union[str, None] = "16d37c0e0a1a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'admin'")
    op.add_column(
        "worker_profiles",
        sa.Column(
            "verification_status",
            sa.String(length=20),
            server_default="not_submitted",
            nullable=False,
        ),
    )
    op.add_column(
        "worker_profiles",
        sa.Column("verification_submission_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "worker_profiles",
        sa.Column(
            "verification_submitted_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "worker_profiles",
        sa.Column(
            "verification_reviewed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "worker_profiles",
        sa.Column(
            "verification_reviewed_by_user_id",
            sa.Uuid(),
            nullable=True,
        ),
    )
    op.add_column(
        "worker_profiles",
        sa.Column("verification_review_note", sa.Text(), nullable=True),
    )
    op.create_foreign_key(
        "fk_worker_profiles_verification_reviewer",
        "worker_profiles",
        "users",
        ["verification_reviewed_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_worker_profiles_verification_status",
        "worker_profiles",
        "verification_status IN "
        "('not_submitted', 'pending', 'verified', 'rejected')",
    )
    op.create_index(
        "ix_worker_profiles_verification_queue",
        "worker_profiles",
        ["verification_status", "verification_submitted_at"],
    )

    op.create_table(
        "worker_verification_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("worker_id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("document_type", sa.String(length=30), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "document_type IN ('identity', 'business_registration')",
            name="ck_worker_verification_documents_type",
        ),
        sa.CheckConstraint(
            "file_size > 0",
            name="ck_worker_verification_documents_file_size",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["worker_profiles.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "storage_key",
            name="uq_worker_verification_storage_key",
        ),
    )
    op.create_index(
        "ix_worker_verification_documents_submission",
        "worker_verification_documents",
        ["worker_id", "submission_id"],
    )

    op.create_table(
        "worker_verification_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("worker_id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=True),
        sa.Column("previous_status", sa.String(length=20), nullable=True),
        sa.Column("new_status", sa.String(length=20), nullable=False),
        sa.Column("changed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "previous_status IS NULL OR previous_status IN "
            "('not_submitted', 'pending', 'verified', 'rejected')",
            name="ck_worker_verification_history_previous_status",
        ),
        sa.CheckConstraint(
            "new_status IN ('not_submitted', 'pending', 'verified', 'rejected')",
            name="ck_worker_verification_history_new_status",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["worker_profiles.id"],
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
        "ix_worker_verification_history_worker_created",
        "worker_verification_history",
        ["worker_id", "created_at"],
    )

    op.execute(
        """
        INSERT INTO worker_verification_history
            (id, worker_id, submission_id, previous_status, new_status,
             changed_by_user_id, note, created_at)
        SELECT gen_random_uuid(), id, NULL, NULL, 'not_submitted',
               NULL, NULL, now()
        FROM worker_profiles
        """
    )


def downgrade() -> None:
    admin_exists = op.get_bind().execute(
        sa.text("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1")
    ).first()
    if admin_exists is not None:
        raise RuntimeError(
            "Cannot downgrade professional verification while administrator accounts exist."
        )

    op.drop_index(
        "ix_worker_verification_history_worker_created",
        table_name="worker_verification_history",
    )
    op.drop_table("worker_verification_history")
    op.drop_index(
        "ix_worker_verification_documents_submission",
        table_name="worker_verification_documents",
    )
    op.drop_table("worker_verification_documents")
    op.drop_index(
        "ix_worker_profiles_verification_queue",
        table_name="worker_profiles",
    )
    op.drop_constraint(
        "ck_worker_profiles_verification_status",
        "worker_profiles",
        type_="check",
    )
    op.drop_constraint(
        "fk_worker_profiles_verification_reviewer",
        "worker_profiles",
        type_="foreignkey",
    )
    for column in (
        "verification_review_note",
        "verification_reviewed_by_user_id",
        "verification_reviewed_at",
        "verification_submitted_at",
        "verification_submission_id",
        "verification_status",
    ):
        op.drop_column("worker_profiles", column)
