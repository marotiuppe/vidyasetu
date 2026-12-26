import enum
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class LeaveStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class SalaryKind(enum.StrEnum):
    EARNING = "earning"
    DEDUCTION = "deduction"


class PayrollStatus(enum.StrEnum):
    DRAFT = "draft"
    FINALISED = "finalised"


class PaymentMode(enum.StrEnum):
    CASH = "cash"
    BANK = "bank"
    CHEQUE = "cheque"
    UPI = "upi"


def _enum(e: type[enum.StrEnum], length: int = 20) -> Enum:
    return Enum(e, native_enum=False, length=length, values_callable=lambda x: [m.value for m in x])


class StaffProfile(TimestampMixin, Base):
    """Employment details of one staff member (optional; created on first save)."""

    __tablename__ = "staff_profiles"
    __table_args__ = (
        UniqueConstraint("user_id"),
        UniqueConstraint("school_id", "employee_code"),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        CheckConstraint(
            "leaving_date IS NULL OR joining_date IS NULL OR leaving_date >= joining_date",
            name="ck_staff_profiles_dates",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    employee_code: Mapped[str | None] = mapped_column(String(30))
    designation: Mapped[str | None] = mapped_column(String(100))
    department: Mapped[str | None] = mapped_column(String(100))
    joining_date: Mapped[date | None] = mapped_column(Date)
    leaving_date: Mapped[date | None] = mapped_column(Date)
    qualification: Mapped[str | None] = mapped_column(String(200))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    address: Mapped[str | None] = mapped_column(String(500))
    emergency_contact: Mapped[str | None] = mapped_column(String(200))


class LeaveType(TimestampMixin, Base):
    """A leave category of the school (school-wide, not per branch)."""

    __tablename__ = "leave_types"
    __table_args__ = (
        UniqueConstraint("school_id", "name"),
        UniqueConstraint("id", "school_id"),
        CheckConstraint("days_per_year >= 0 AND days_per_year <= 365", name="ck_leave_types_days"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(60))
    days_per_year: Mapped[int] = mapped_column(Integer)
    is_paid: Mapped[bool] = mapped_column(Boolean)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class LeaveRequest(TimestampMixin, Base):
    """A staff member's leave for a date range. Counted in half days (2 = one day)."""

    __tablename__ = "leave_requests"
    __table_args__ = (
        Index("ix_leave_requests_user_from", "user_id", "from_date"),
        Index("ix_leave_requests_branch_status", "branch_id", "status"),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        ForeignKeyConstraint(
            ["leave_type_id", "school_id"], ["leave_types.id", "leave_types.school_id"]
        ),
        CheckConstraint("from_date <= to_date", name="ck_leave_requests_dates"),
        CheckConstraint("half_days >= 1", name="ck_leave_requests_half_days"),
        CheckConstraint(
            "NOT half_day OR from_date = to_date", name="ck_leave_requests_half_day_single"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    leave_type_id: Mapped[int] = mapped_column()
    from_date: Mapped[date] = mapped_column(Date)
    to_date: Mapped[date] = mapped_column(Date)
    half_day: Mapped[bool] = mapped_column(Boolean, default=False)
    half_days: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[LeaveStatus] = mapped_column(_enum(LeaveStatus), default=LeaveStatus.PENDING)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(300))
    # Staff attendance this approval changed: [{date, previous, previous_remark}] where
    # `previous` is null when the approval created the row. Cancelling restores it exactly.
    attendance_snapshot: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)


class SalaryLine(TimestampMixin, Base):
    """One earning or deduction line of a staff member's salary (replaced as a whole)."""

    __tablename__ = "salary_lines"
    __table_args__ = (
        Index("ix_salary_lines_user", "user_id"),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        CheckConstraint("amount_paise > 0", name="ck_salary_lines_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[SalaryKind] = mapped_column(_enum(SalaryKind))
    amount_paise: Mapped[int] = mapped_column(Integer)


class PayrollRun(TimestampMixin, Base):
    """Payroll for one branch and calendar month. Finalised runs are never changed."""

    __tablename__ = "payroll_runs"
    __table_args__ = (
        UniqueConstraint("branch_id", "year", "month"),
        UniqueConstraint("id", "branch_id"),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        CheckConstraint("month >= 1 AND month <= 12", name="ck_payroll_runs_month"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column()
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    status: Mapped[PayrollStatus] = mapped_column(_enum(PayrollStatus), default=PayrollStatus.DRAFT)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    finalised_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Payslip(TimestampMixin, Base):
    """One staff member's pay for one payroll run. Money in integer paise."""

    __tablename__ = "payslips"
    __table_args__ = (
        UniqueConstraint("run_id", "user_id"),
        Index("ix_payslips_user", "user_id"),
        ForeignKeyConstraint(
            ["run_id", "branch_id"], ["payroll_runs.id", "payroll_runs.branch_id"]
        ),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        CheckConstraint("net_paise >= 0", name="ck_payslips_net"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column()
    run_id: Mapped[int] = mapped_column()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    gross_paise: Mapped[int] = mapped_column(Integer)
    deductions_paise: Mapped[int] = mapped_column(Integer)
    unpaid_half_days: Mapped[int] = mapped_column(Integer)
    loss_of_pay_paise: Mapped[int] = mapped_column(Integer)
    net_paise: Mapped[int] = mapped_column(Integer)
    # Snapshot of the salary lines at generation: [{name, kind, amount_paise}].
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    paid_on: Mapped[date | None] = mapped_column(Date)
    payment_mode: Mapped[PaymentMode | None] = mapped_column(_enum(PaymentMode, 10))
