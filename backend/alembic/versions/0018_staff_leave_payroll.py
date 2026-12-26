"""staff records, leave and payroll: staff profiles, leave types and requests, salary lines,
payroll runs and payslips

Every table carries school_id. Branch-level tables use the composite (branch_id, school_id) key so
a row can never point at another school's branch, and leave requests and payslips point at their
branch-level parents with composite keys as well.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-26 18:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def _ts() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "staff_profiles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("employee_code", sa.String(length=30), nullable=True),
        sa.Column("designation", sa.String(length=100), nullable=True),
        sa.Column("department", sa.String(length=100), nullable=True),
        sa.Column("joining_date", sa.Date(), nullable=True),
        sa.Column("leaving_date", sa.Date(), nullable=True),
        sa.Column("qualification", sa.String(length=200), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("emergency_contact", sa.String(length=200), nullable=True),
        *_ts(),
        sa.CheckConstraint(
            "leaving_date IS NULL OR joining_date IS NULL OR leaving_date >= joining_date",
            name="ck_staff_profiles_dates",
        ),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
        sa.UniqueConstraint("school_id", "employee_code"),
    )
    op.create_index("ix_staff_profiles_school_id", "staff_profiles", ["school_id"])
    op.create_index("ix_staff_profiles_branch_id", "staff_profiles", ["branch_id"])

    op.create_table(
        "leave_types",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("days_per_year", sa.Integer(), nullable=False),
        sa.Column("is_paid", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_ts(),
        sa.CheckConstraint(
            "days_per_year >= 0 AND days_per_year <= 365", name="ck_leave_types_days"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "name"),
        sa.UniqueConstraint("id", "school_id"),
    )
    op.create_index("ix_leave_types_school_id", "leave_types", ["school_id"])

    op.create_table(
        "leave_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("leave_type_id", sa.Integer(), nullable=False),
        sa.Column("from_date", sa.Date(), nullable=False),
        sa.Column("to_date", sa.Date(), nullable=False),
        sa.Column("half_day", sa.Boolean(), nullable=False),
        sa.Column("half_days", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "approved",
                "rejected",
                "cancelled",
                name="leavestatus",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("decided_by", sa.Integer(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.String(length=300), nullable=True),
        sa.Column("attendance_snapshot", sa.JSON(), nullable=True),
        *_ts(),
        sa.CheckConstraint("from_date <= to_date", name="ck_leave_requests_dates"),
        sa.CheckConstraint("half_days >= 1", name="ck_leave_requests_half_days"),
        sa.CheckConstraint(
            "NOT half_day OR from_date = to_date", name="ck_leave_requests_half_day_single"
        ),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.ForeignKeyConstraint(
            ["leave_type_id", "school_id"], ["leave_types.id", "leave_types.school_id"]
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_leave_requests_school_id", "leave_requests", ["school_id"])
    op.create_index("ix_leave_requests_user_id", "leave_requests", ["user_id"])
    op.create_index("ix_leave_requests_user_from", "leave_requests", ["user_id", "from_date"])
    op.create_index("ix_leave_requests_branch_status", "leave_requests", ["branch_id", "status"])

    op.create_table(
        "salary_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("earning", "deduction", name="salarykind", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        *_ts(),
        sa.CheckConstraint("amount_paise > 0", name="ck_salary_lines_amount"),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_salary_lines_school_id", "salary_lines", ["school_id"])
    op.create_index("ix_salary_lines_branch_id", "salary_lines", ["branch_id"])
    op.create_index("ix_salary_lines_user", "salary_lines", ["user_id"])

    op.create_table(
        "payroll_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("draft", "finalised", name="payrollstatus", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("finalised_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.CheckConstraint("month >= 1 AND month <= 12", name="ck_payroll_runs_month"),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("branch_id", "year", "month"),
        sa.UniqueConstraint("id", "branch_id"),
    )
    op.create_index("ix_payroll_runs_school_id", "payroll_runs", ["school_id"])

    op.create_table(
        "payslips",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("gross_paise", sa.Integer(), nullable=False),
        sa.Column("deductions_paise", sa.Integer(), nullable=False),
        sa.Column("unpaid_half_days", sa.Integer(), nullable=False),
        sa.Column("loss_of_pay_paise", sa.Integer(), nullable=False),
        sa.Column("net_paise", sa.Integer(), nullable=False),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=True),
        sa.Column(
            "payment_mode",
            sa.Enum(
                "cash", "bank", "cheque", "upi", name="paymentmode", native_enum=False, length=10
            ),
            nullable=True,
        ),
        *_ts(),
        sa.CheckConstraint("net_paise >= 0", name="ck_payslips_net"),
        sa.ForeignKeyConstraint(
            ["run_id", "branch_id"], ["payroll_runs.id", "payroll_runs.branch_id"]
        ),
        sa.ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "user_id"),
    )
    op.create_index("ix_payslips_school_id", "payslips", ["school_id"])
    op.create_index("ix_payslips_user", "payslips", ["user_id"])


def downgrade() -> None:
    op.drop_table("payslips")
    op.drop_table("payroll_runs")
    op.drop_table("salary_lines")
    op.drop_table("leave_requests")
    op.drop_table("leave_types")
    op.drop_table("staff_profiles")
