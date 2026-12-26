"""Response shapes for the role dashboard. `null` means the section is not for the caller's role;
an empty list means it applies but has nothing to show."""

from datetime import date

from pydantic import BaseModel, Field

from app.modules.attendance.models import AttendanceStatus


class StatOut(BaseModel):
    key: str
    value: int
    total: int | None = None


class ChildOut(BaseModel):
    student_id: int
    name: str
    class_label: str | None
    attendance_percent: int | None
    today_status: AttendanceStatus | None
    fees_due_paise: int | None
    homework_count: int | None


class SectionToMarkOut(BaseModel):
    id: int
    label: str


class RecentPaymentOut(BaseModel):
    id: int
    label: str
    amount_paise: int
    date: date


class DashboardBranchOut(BaseModel):
    id: int
    name: str
    students: int
    present_today: int
    marked_today: int
    due_paise: int


class RecentAdmissionOut(BaseModel):
    id: int
    label: str
    date: date


class DashboardOut(BaseModel):
    role: str
    stats: list[StatOut] = Field(default_factory=list)
    children: list[ChildOut] | None = None
    sections_to_mark: list[SectionToMarkOut] | None = None
    recent_payments: list[RecentPaymentOut] | None = None
    branches: list[DashboardBranchOut] | None = None
    recent_admissions: list[RecentAdmissionOut] | None = None
