"""Request and response schemas for staff records, leave and payroll. Money is integer paise and
leave counts are integer half days (2 = one day)."""

from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.staff.models import PaymentMode, SalaryKind

MAX_PAISE = 10_000_000_00  # per single amount

Paise = Annotated[int, Field(strict=True, gt=0, le=MAX_PAISE)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Name60 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
# Length limits sit on the str inside the union, so an explicit null never reaches them.
OptCode = Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)] | None
OptShort = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None
OptLong = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None
OptContact = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None


def _reject_nulls(model: BaseModel, *names: str) -> None:
    for name in names:
        if name in model.model_fields_set and getattr(model, name) is None:
            raise ValueError(f"{name} cannot be null")


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- staff directory and profiles ----


class StaffOut(BaseModel):
    user_id: int
    full_name: str
    username: str
    role: str
    branch_id: int | None
    branch_name: str | None
    phone: str | None
    employee_code: str | None
    designation: str | None
    department: str | None
    joining_date: date | None
    leaving_date: date | None
    qualification: str | None
    date_of_birth: date | None
    address: str | None
    emergency_contact: str | None


class StaffPage(BaseModel):
    items: list[StaffOut]
    total: int
    page: int
    page_size: int


class ProfileIn(_In):
    """Replaces the whole profile: a field left out is cleared."""

    employee_code: OptCode = None
    designation: OptShort = None
    department: OptShort = None
    joining_date: date | None = None
    leaving_date: date | None = None
    qualification: OptLong = None
    date_of_birth: date | None = None
    address: OptLong = None
    emergency_contact: OptContact = None

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.joining_date and self.leaving_date and self.leaving_date < self.joining_date:
            raise ValueError("leaving_date must not be before joining_date")
        return self


# ---- leave ----


class LeaveTypeIn(_In):
    name: Name60
    days_per_year: int = Field(ge=0, le=365)
    is_paid: bool
    is_active: bool = True


class LeaveTypePatch(_In):
    name: Name60 | None = None
    days_per_year: int | None = Field(default=None, ge=0, le=365)
    is_paid: bool | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null(self) -> Self:
        _reject_nulls(self, "name", "days_per_year", "is_paid", "is_active")
        return self


class LeaveTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    days_per_year: int
    is_paid: bool
    is_active: bool


class BalanceOut(BaseModel):
    leave_type_id: int
    name: str
    is_paid: bool
    total_half_days: int
    used_half_days: int
    remaining_half_days: int


class LeaveIn(_In):
    leave_type_id: int = Field(ge=1)
    from_date: date
    to_date: date
    half_day: bool = False
    reason: Reason

    @model_validator(mode="after")
    def _half_day(self) -> Self:
        if self.half_day and self.from_date != self.to_date:
            raise ValueError("a half day must have the same from and to date")
        if self.to_date < self.from_date:
            raise ValueError("to_date must not be before from_date")
        return self


class LeaveDecisionIn(_In):
    note: Note | None = None


class LeaveOut(BaseModel):
    id: int
    user_id: int
    full_name: str
    leave_type_id: int
    leave_type_name: str
    from_date: date
    to_date: date
    half_day: bool
    half_days: int
    reason: str
    status: str
    decision_note: str | None
    can_decide: bool
    can_cancel: bool


class LeavePage(BaseModel):
    items: list[LeaveOut]
    total: int
    page: int
    page_size: int


# ---- salary and payroll ----


class SalaryLineIn(_In):
    name: Text
    kind: SalaryKind
    amount_paise: Paise


class SalaryIn(_In):
    lines: list[SalaryLineIn] = Field(max_length=60)


class SalaryLineOut(BaseModel):
    name: str
    kind: str
    amount_paise: int


class SalaryOut(BaseModel):
    lines: list[SalaryLineOut]
    gross_paise: int
    deductions_paise: int


class RunCreate(_In):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    branch_id: int | None = Field(default=None, ge=1)


class RunOut(BaseModel):
    id: int
    branch_id: int
    branch_name: str
    year: int
    month: int
    status: str
    staff_count: int
    net_total_paise: int


class PayslipOut(BaseModel):
    id: int
    run_id: int
    user_id: int
    full_name: str
    year: int
    month: int
    status: str  # draft, finalised or paid
    gross_paise: int
    deductions_paise: int
    unpaid_half_days: int
    loss_of_pay_paise: int
    net_paise: int
    lines: list[SalaryLineOut]
    paid_on: date | None
    payment_mode: str | None


class RunDetail(RunOut):
    payslips: list[PayslipOut]


class PaidIn(_In):
    paid_on: date
    payment_mode: PaymentMode
