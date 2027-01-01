"""notification_logs: in-app alerts (one row per alert delivered to one user)

Each row is a user's inbox entry and the school's delivery log. A unique (recipient, dedupe key)
pair makes every alert idempotent. Params hold school facts only, never personal data.

Revision ID: 0023
Revises: 0022
Create Date: 2027-01-01 10:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_EVENTS = (
    "attendance_absent",
    "homework",
    "notice",
    "result_published",
    "fee_payment",
    "fee_due",
)


def upgrade() -> None:
    op.create_table(
        "notification_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("recipient_user_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=True),
        sa.Column(
            "event_type",
            sa.Enum(*_EVENTS, name="alertevent", native_enum=False, length=30),
            nullable=False,
        ),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("dedupe_key", sa.String(length=120), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("sent", "cancelled", name="alertstatus", native_enum=False, length=12),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "recipient_user_id", "dedupe_key", name="uq_notification_logs_recipient_key"
        ),
    )
    op.create_index("ix_notification_logs_school_id", "notification_logs", ["school_id"])
    op.create_index(
        "ix_notification_logs_recipient_user_id", "notification_logs", ["recipient_user_id"]
    )
    op.create_index(
        "ix_notification_logs_school_event",
        "notification_logs",
        ["school_id", "event_type", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_notification_logs_school_event", table_name="notification_logs")
    op.drop_index("ix_notification_logs_recipient_user_id", table_name="notification_logs")
    op.drop_index("ix_notification_logs_school_id", table_name="notification_logs")
    op.drop_table("notification_logs")
