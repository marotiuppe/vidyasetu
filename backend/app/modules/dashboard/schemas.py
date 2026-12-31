"""Response shapes for the role dashboard. `null` means the section is not for the caller's role;
an empty list means it applies but has nothing to show."""

from datetime import date, time

from pydantic import BaseModel, Field

from app.core.schema_types import UtcDateTime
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


class AttendanceDayOut(BaseModel):
    date: date
    present: int
    marked: int


class FeeSummaryOut(BaseModel):
    billed_paise: int
    collected_paise: int
    overdue_paise: int


class ClassAttendanceOut(BaseModel):
    section_id: int
    label: str
    present: int
    marked: int


class HolidayOut(BaseModel):
    date: date
    name: str


class FeeMonthOut(BaseModel):
    month: str  # "YYYY-MM"
    amount_paise: int


class ActivityOut(BaseModel):
    id: int
    action: str
    actor_name: str | None
    at: UtcDateTime


class PeriodOut(BaseModel):
    """One of today's lessons of a teacher."""

    id: int
    start: time
    end: time
    subject: str
    section: str


class HomeworkDueOut(BaseModel):
    id: int
    title: str
    subject: str
    section: str
    due: date


class ViewablePersonOut(BaseModel):
    """Someone whose dashboard the caller may open."""

    id: int
    name: str
    branch_name: str | None


class DashboardOut(BaseModel):
    role: str
    stats: list[StatOut] = Field(default_factory=list)
    children: list[ChildOut] | None = None
    sections_to_mark: list[SectionToMarkOut] | None = None
    recent_payments: list[RecentPaymentOut] | None = None
    branches: list[DashboardBranchOut] | None = None
    recent_admissions: list[RecentAdmissionOut] | None = None
    attendance_trend: list[AttendanceDayOut] | None = None
    fee_summary: FeeSummaryOut | None = None
    attention: list[StatOut] | None = None
    class_attendance: list[ClassAttendanceOut] | None = None
    holidays: list[HolidayOut] | None = None
    fee_months: list[FeeMonthOut] | None = None
    activity: list[ActivityOut] | None = None
    periods: list[PeriodOut] | None = None
    homework: list[HomeworkDueOut] | None = None
