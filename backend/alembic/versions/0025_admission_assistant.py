"""admission assistant: chat answers (admission_faqs) and enquiries from the public chat
(admission_leads). The on/off switch is a registered setting, so it needs no column here.

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

_JSON_LIST = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "admission_faqs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("schools.id"), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("question", sa.String(300), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("keywords", sa.String(300), nullable=True),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        # A null branch means every branch; a non-null one must belong to the same school.
        sa.ForeignKeyConstraint(
            ["branch_id", "school_id"], ["branches.id", "branches.school_id"]
        ),
    )
    op.create_index("ix_admission_faqs_school_id", "admission_faqs", ["school_id"])
    op.create_index(
        "ix_admission_faqs_school_branch", "admission_faqs", ["school_id", "branch_id"]
    )

    op.create_table(
        "admission_leads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("schools.id"), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("class_id", sa.Integer(), nullable=True),
        sa.Column("parent_name", sa.String(200), nullable=False),
        sa.Column("student_name", sa.String(200), nullable=True),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("preferred_visit_date", sa.Date(), nullable=True),
        sa.Column("chat_history", _JSON_LIST, nullable=False),
        sa.Column(
            "lead_status",
            sa.Enum(
                "new",
                "contacted",
                "visit_scheduled",
                "visited",
                "admitted",
                "closed",
                name="admissionleadstatus",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["branch_id", "school_id"], ["branches.id", "branches.school_id"]
        ),
        sa.ForeignKeyConstraint(
            ["class_id", "branch_id"], ["classes.id", "classes.branch_id"]
        ),
    )
    op.create_index("ix_admission_leads_school_id", "admission_leads", ["school_id"])
    op.create_index("ix_admission_leads_branch_id", "admission_leads", ["branch_id"])
    op.create_index(
        "ix_admission_leads_school_created", "admission_leads", ["school_id", "created_at"]
    )
    op.create_index(
        "ix_admission_leads_school_status", "admission_leads", ["school_id", "lead_status"]
    )


def downgrade() -> None:
    op.drop_index("ix_admission_leads_school_status", table_name="admission_leads")
    op.drop_index("ix_admission_leads_school_created", table_name="admission_leads")
    op.drop_index("ix_admission_leads_branch_id", table_name="admission_leads")
    op.drop_index("ix_admission_leads_school_id", table_name="admission_leads")
    op.drop_table("admission_leads")
    op.drop_index("ix_admission_faqs_school_branch", table_name="admission_faqs")
    op.drop_index("ix_admission_faqs_school_id", table_name="admission_faqs")
    op.drop_table("admission_faqs")
