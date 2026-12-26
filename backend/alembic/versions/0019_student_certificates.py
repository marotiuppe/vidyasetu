"""student certificates: bonafide, transfer and leaving certificates with serial numbers, a
snapshot of what was printed, and cancellation

Every row carries school_id and branch_id (the branch it was issued in), with composite keys to
the school's branch. The student link is school-level (students.id, students.school_id), like the
other student tables since migration 0014, so a student can change branch and keep their
certificates. At most one issued transfer or leaving certificate per student is enforced by a
partial unique index.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-26 20:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

_ONE_LEAVING = "status = 'issued' AND type IN ('transfer', 'leaving')"


def _ts() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "certificates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "bonafide",
                "transfer",
                "leaving",
                name="certificatetype",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("serial_no", sa.String(length=40), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("purpose", sa.String(length=200), nullable=True),
        sa.Column("leaving_date", sa.Date(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("conduct", sa.String(length=300), nullable=True),
        sa.Column("remarks", sa.String(length=500), nullable=True),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "issued",
                "cancelled",
                name="certificatestatus",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column(
            "previous_student_status",
            sa.Enum(
                "active",
                "left",
                "transferred",
                "passed_out",
                name="studentstatus",
                native_enum=False,
                length=20,
            ),
            nullable=True,
        ),
        sa.Column("issued_by", sa.Integer(), nullable=False),
        sa.Column("cancelled_by", sa.Integer(), nullable=True),
        sa.Column("cancel_reason", sa.String(length=300), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        sa.ForeignKeyConstraint(["issued_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["cancelled_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "serial_no"),
        sa.UniqueConstraint("id", "school_id"),
    )
    op.create_index("ix_certificates_school_id", "certificates", ["school_id"])
    op.create_index("ix_certificates_branch_id", "certificates", ["branch_id"])
    op.create_index("ix_certificates_student_id", "certificates", ["student_id"])
    op.create_index(
        "uq_certificates_one_leaving_per_student",
        "certificates",
        ["student_id"],
        unique=True,
        sqlite_where=sa.text(_ONE_LEAVING),
        postgresql_where=sa.text(_ONE_LEAVING),
    )


def downgrade() -> None:
    op.drop_index("uq_certificates_one_leaving_per_student", table_name="certificates")
    op.drop_index("ix_certificates_student_id", table_name="certificates")
    op.drop_index("ix_certificates_branch_id", table_name="certificates")
    op.drop_index("ix_certificates_school_id", table_name="certificates")
    op.drop_table("certificates")
