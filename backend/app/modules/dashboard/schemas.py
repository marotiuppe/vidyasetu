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


class LessonOut(BaseModel):
    """One of today's lessons of a child."""

    id: int
    start: time
    end: time
    subject: str


class DayMarkOut(BaseModel):
    date: date
    status: str
    remark: str | None = None


class MonthAttendanceOut(BaseModel):
    month: str  # "2026-12"
    present: int
    marked: int


class ChildAttendanceOut(BaseModel):
    """This academic year's attendance of one child."""

    present: int
    absent: int
    leave: int
    months: list[MonthAttendanceOut]
    days: list[DayMarkOut]  # every marked day, oldest first


class ChildInvoiceOut(BaseModel):
    id: int
    title: str
    due_date: date
    balance_paise: int


class ChildPaymentOut(BaseModel):
    id: int
    receipt_no: str
    paid_on: date
    amount_paise: int


class ChildFeesOut(BaseModel):
    billed_paise: int
    paid_paise: int
    pending: list[ChildInvoiceOut]  # unpaid, oldest due first
    payments: list[ChildPaymentOut]  # newest first


class SubjectScoreOut(BaseModel):
    name: str
    percent: float
    grade: str | None


class LatestResultOut(BaseModel):
    """The newest term with published marks."""

    term: str
    percent: float
    grade: str | None
    rank: int | None = None
    subjects: list[SubjectScoreOut] = []


class ChildOut(BaseModel):
    student_id: int
    name: str
    class_label: str | None
    attendance_percent: int | None
    today_status: AttendanceStatus | None
    fees_due_paise: int | None
    homework_count: int | None
    # The oldest due date among the unpaid invoices.
    fees_due_date: date | None = None
    # `None` when the timetable or results are not shown to families.
    lessons: list[LessonOut] | None = None
    results_shown: bool = False
    latest_result: LatestResultOut | None = None
    roll_no: int | None = None
    branch_name: str | None = None
    attendance: ChildAttendanceOut | None = None
    fees: ChildFeesOut | None = None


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


class RegisterOut(BaseModel):
    """Today's attendance of one of a teacher's sections."""

    section_id: int
    label: str
    students: int
    present: int
    marked: int


class WeekdayLoadOut(BaseModel):
    weekday: int  # 1 = Monday
    periods: int


class EnquiryOut(BaseModel):
    """An admission application still waiting for a decision."""

    id: int
    name: str
    class_name: str | None
    status: str
    date: date


class ClassStrengthOut(BaseModel):
    label: str
    students: int


class IssuedCertificateOut(BaseModel):
    id: int
    type: str
    name: str
    date: date


class LeaveWaitingOut(BaseModel):
    id: int
    name: str
    leave_type: str
    from_date: date
    to_date: date
    half_day: bool


class StaffAwayOut(BaseModel):
    id: int
    name: str
    role: str
    status: str


class OverdueStudentOut(BaseModel):
    student_id: int
    name: str
    class_label: str | None
    amount_paise: int
    since: date  # the oldest unpaid due date
    invoices: int


class MethodTotalOut(BaseModel):
    method: str
    amount_paise: int
    receipts: int


class ClassDueOut(BaseModel):
    label: str
    amount_paise: int


class DashboardOut(BaseModel):
    role: str
    stats: list[StatOut] = Field(default_factory=list)
    children: list[ChildOut] | None = None
    recent_payments: list[RecentPaymentOut] | None = None
    branches: list[DashboardBranchOut] | None = None
    attendance_trend: list[AttendanceDayOut] | None = None
    fee_summary: FeeSummaryOut | None = None
    attention: list[StatOut] | None = None
    class_attendance: list[ClassAttendanceOut] | None = None
    holidays: list[HolidayOut] | None = None
    fee_months: list[FeeMonthOut] | None = None
    activity: list[ActivityOut] | None = None
    periods: list[PeriodOut] | None = None
    homework: list[HomeworkDueOut] | None = None
    # Teacher and headmaster: `registers` is empty on a day without school (`working_day` false).
    registers: list[RegisterOut] | None = None
    working_day: bool = True
    week_load: list[WeekdayLoadOut] | None = None
    # Clerk
    pipeline: list[StatOut] | None = None
    enquiries: list[EnquiryOut] | None = None
    class_strength: list[ClassStrengthOut] | None = None
    certificates: list[IssuedCertificateOut] | None = None
    # Headmaster
    leave_waiting: list[LeaveWaitingOut] | None = None
    staff_away: list[StaffAwayOut] | None = None
    # Accountant
    overdue_students: list[OverdueStudentOut] | None = None
    month_methods: list[MethodTotalOut] | None = None
    class_dues: list[ClassDueOut] | None = None
