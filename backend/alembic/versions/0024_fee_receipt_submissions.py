"""fee receipt submissions (parent UPI and bank receipt uploads, manual approval)

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

_OPEN = sa.text("status <> 'rejected'")


def upgrade() -> None:
    op.create_table(
        "fee_receipt_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("schools.id"), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("image", sa.LargeBinary(), nullable=False),
        sa.Column("content_type", sa.String(20), nullable=False),
        sa.Column("image_sha256", sa.String(64), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("utr_number", sa.String(35), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "approved",
                "rejected",
                name="feereceiptstatus",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("rejection_reason", sa.String(200), nullable=True),
        sa.Column("payment_id", sa.Integer(), sa.ForeignKey("payments.id"), nullable=True),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["student_id", "school_id"], ["students.id", "students.school_id"]
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id", "branch_id"], ["invoices.id", "invoices.branch_id"]
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id", "student_id"], ["invoices.id", "invoices.student_id"]
        ),
        sa.ForeignKeyConstraint(
            ["branch_id", "school_id"], ["branches.id", "branches.school_id"]
        ),
    )
    op.create_index(
        "ix_fee_receipt_submissions_school_id", "fee_receipt_submissions", ["school_id"]
    )
    op.create_index(
        "ix_fee_receipt_submissions_branch_id", "fee_receipt_submissions", ["branch_id"]
    )
    op.create_index(
        "ix_fee_receipt_submissions_student_id", "fee_receipt_submissions", ["student_id"]
    )
    op.create_index(
        "ix_fee_receipt_submissions_invoice_id", "fee_receipt_submissions", ["invoice_id"]
    )
    op.create_index(
        "ix_fee_receipts_invoice_status",
        "fee_receipt_submissions",
        ["invoice_id", "status"],
    )
    op.create_index(
        "uq_fee_receipts_school_utr_open",
        "fee_receipt_submissions",
        ["school_id", "utr_number"],
        unique=True,
        sqlite_where=_OPEN,
        postgresql_where=_OPEN,
    )
    op.create_index(
        "uq_fee_receipts_school_sha_open",
        "fee_receipt_submissions",
        ["school_id", "image_sha256"],
        unique=True,
        sqlite_where=_OPEN,
        postgresql_where=_OPEN,
    )


def downgrade() -> None:
    op.drop_index("uq_fee_receipts_school_sha_open", table_name="fee_receipt_submissions")
    op.drop_index("uq_fee_receipts_school_utr_open", table_name="fee_receipt_submissions")
    op.drop_index("ix_fee_receipts_invoice_status", table_name="fee_receipt_submissions")
    op.drop_index("ix_fee_receipt_submissions_invoice_id", table_name="fee_receipt_submissions")
    op.drop_index("ix_fee_receipt_submissions_student_id", table_name="fee_receipt_submissions")
    op.drop_index("ix_fee_receipt_submissions_branch_id", table_name="fee_receipt_submissions")
    op.drop_index("ix_fee_receipt_submissions_school_id", table_name="fee_receipt_submissions")
    op.drop_table("fee_receipt_submissions")
