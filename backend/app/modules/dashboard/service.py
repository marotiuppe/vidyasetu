"""Role dashboards: a read-only summary shaped by the signed-in user's role.

Scope comes only from the token's user, never from the client. Each figure reuses the rule of the
module that owns it:
- students: active students in scope (`scope_students`).
- attendance: "present" is PRESENT only; "marked" is any record that day; percentages are
  present / marked days (leave counts as marked, as in the attendance module).
- staff attendance: the same rule over active staff of STAFF_ROLES.
- fees: due = billed minus received payments on non-cancelled invoices, positive balances only;
  collected = received payments dated today (reversed payments are left out).
- admissions: open = enquiry or applied.
- homework: open = due on or after today (the homework module's rule).

Settings are honoured as the module routers honour them: a switched-off module (`feature.*`) adds
nothing here, and a family sees attendance or fees only when the school's portal switches allow it.
Branch-level staff without a branch get zeros and empty lists (never the whole school).
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import status
from sqlalchemy import case, distinct, false, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.tenant import (
    scope_admissions,
    scope_branches,
    scope_certificates,
    scope_exams,
    scope_fees,
    scope_holidays,
    scope_leave_requests,
    scope_students,
    scope_tenant,
)
from app.db.base import as_utc
from app.modules.academics.models import AcademicYear, SchoolClass, Section
from app.modules.admissions.models import AdmissionApplication, ApplicationStatus
from app.modules.attendance.models import (
    AttendanceRecord,
    AttendanceStatus,
    Holiday,
    StaffAttendance,
    StaffStatus,
)
from app.modules.attendance.service import (
    IST,
    STAFF_ROLES,
    day_rules,
    student_attendance,
    today,
)
from app.modules.audit import service as audit_service
from app.modules.branches.models import Branch
from app.modules.certificates.models import Certificate, CertificateStatus
from app.modules.dashboard.schemas import (
    ActivityOut,
    AttendanceDayOut,
    ChildAttendanceOut,
    ChildFeesOut,
    ChildInvoiceOut,
    ChildOut,
    ChildPaymentOut,
    ClassAttendanceOut,
    ClassDueOut,
    ClassStrengthOut,
    DashboardBranchOut,
    DashboardOut,
    DayMarkOut,
    EnquiryOut,
    FeeMonthOut,
    FeeSummaryOut,
    HolidayOut,
    HomeworkDueOut,
    IssuedCertificateOut,
    LatestResultOut,
    LeaveWaitingOut,
    LessonOut,
    MethodTotalOut,
    MonthAttendanceOut,
    OverdueStudentOut,
    PeriodOut,
    RecentPaymentOut,
    RegisterOut,
    StaffAwayOut,
    StatOut,
    SubjectScoreOut,
    ViewablePersonOut,
    WeekdayLoadOut,
)
from app.modules.exams import results_service
from app.modules.exams.models import Subject
from app.modules.fees.models import Invoice, Payment, PaymentStatus

# `_Money` is the fee balance rule, shared with the fee screens.
from app.modules.fees.service import _Money, student_fees
from app.modules.homework.models import Homework
from app.modules.schools.models import School
from app.modules.settings import service as settings_service
from app.modules.staff.common import HEADMASTER_DECIDES
from app.modules.staff.models import LeaveRequest, LeaveStatus, LeaveType
from app.modules.students.models import Enrollment, Guardian, Student, StudentStatus
from app.modules.timetable.models import PeriodSlot, TimetableEntry
from app.modules.users.models import Role, User

# Staff who belong to one branch and so are unscoped when they have no branch.
_BRANCH_STAFF = frozenset(
    {Role.MANAGEMENT, Role.HEADMASTER, Role.TEACHER, Role.ACCOUNTANT, Role.CLERK}
)
_OPEN_ADMISSIONS = (ApplicationStatus.ENQUIRY, ApplicationStatus.APPLIED)
_RECENT = 5
_TREND_DAYS = 14
_FEE_MONTHS = 6
_ACTIVITY = 6
# Day-to-day work worth showing on the home page. Sign-ins, reads and exports stay in the audit log.
_ACTIVITY_ACTIONS = (
    "admission.converted",
    "admission.created",
    "admission.online_applied",
    "attendance.saved",
    "certificate.issued",
    "exam.published",
    "fee.payment_recorded",
    "fee.payment_reversed",
    "leave.approved",
    "leave.rejected",
    "notice.created",
    "staff_attendance.saved",
    "student.created",
    "student.imported",
    "user.created",
)


# Rows in each of a child's fee lists.
_CHILD_ROWS = 4


@dataclass(frozen=True)
class _Ctx:
    user: User
    day: date
    features: dict[str, bool]
    year: AcademicYear | None
    # Set when a branch-level viewer looks at a family: only children of this branch are shown.
    only_branch: int | None = None
    # Set when the school owner narrows to one branch: `user` then stands for that branch.
    owner: User | None = None

    def on(self, feature: str) -> bool:
        return self.features.get(feature, False)

    @property
    def unscoped(self) -> bool:
        return self.user.role in _BRANCH_STAFF and self.user.branch_id is None


# ---- small helpers ----


async def _count(db: AsyncSession, stmt: Any) -> int:
    return int((await db.scalar(stmt)) or 0)


def _present_sum(status_col: Any, present: Any) -> Any:
    return func.coalesce(func.sum(case((status_col == present, 1), else_=0)), 0)


def _due_sum(m: _Money) -> Any:
    """Positive balances only: an overpaid invoice owes nothing."""
    return func.coalesce(func.sum(case((m.balance > 0, m.balance), else_=0)), 0)


def _pct(present: int, marked: int) -> int | None:
    return int(round(present * 100 / marked)) if marked else None


def _name(first: str, last: str) -> str:
    return f"{first} {last}".strip()


def _ist_date(value: datetime) -> date:
    return as_utc(value).astimezone(IST).date()


async def _current_year(db: AsyncSession, school_id: int) -> AcademicYear | None:
    return await db.scalar(
        select(AcademicYear)
        .where(AcademicYear.school_id == school_id, AcademicYear.is_current.is_(True))
        .limit(1)
    )


async def _is_working_day(db: AsyncSession, user: User, day: date) -> bool:
    rules = await day_rules(db, user, day)
    return rules.reason(user.school_id, user.branch_id) is None


# ---- students and attendance ----


def _attendance_select(ctx: _Ctx, *cols: Any) -> Any:
    """Student attendance records of today for active students in scope.
    Columns: `cols`, then marked count, then present count."""
    return scope_students(
        select(
            *cols,
            func.count(AttendanceRecord.id),
            _present_sum(AttendanceRecord.status, AttendanceStatus.PRESENT),
        )
        .select_from(AttendanceRecord)
        .join(Student, Student.id == AttendanceRecord.student_id),
        ctx.user,
    ).where(AttendanceRecord.date == ctx.day, Student.status == StudentStatus.ACTIVE)


async def _students(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(
        db,
        scope_students(select(func.count(Student.id)), ctx.user).where(
            Student.status == StudentStatus.ACTIVE
        ),
    )


async def _attendance_today(db: AsyncSession, ctx: _Ctx) -> tuple[int, int]:
    """(present, marked) for today."""
    if ctx.unscoped:
        return 0, 0
    marked, present = (await db.execute(_attendance_select(ctx))).one()
    return int(present), int(marked)


async def _attendance_trend(db: AsyncSession, ctx: _Ctx) -> list[AttendanceDayOut]:
    """Student attendance of the last two weeks, one row per day that has any record."""
    if ctx.unscoped:
        return []
    rows = await db.execute(
        scope_students(
            select(
                AttendanceRecord.date,
                func.count(AttendanceRecord.id),
                _present_sum(AttendanceRecord.status, AttendanceStatus.PRESENT),
            )
            .select_from(AttendanceRecord)
            .join(Student, Student.id == AttendanceRecord.student_id),
            ctx.user,
        )
        .where(
            AttendanceRecord.date > ctx.day - timedelta(days=_TREND_DAYS),
            AttendanceRecord.date <= ctx.day,
            Student.status == StudentStatus.ACTIVE,
        )
        .group_by(AttendanceRecord.date)
        .order_by(AttendanceRecord.date)
    )
    return [
        AttendanceDayOut(date=day, present=int(present), marked=int(marked))
        for day, marked, present in rows.all()
    ]


async def _class_attendance(db: AsyncSession, ctx: _Ctx) -> list[ClassAttendanceOut]:
    """Today's attendance of each marked section, the lowest share first."""
    if ctx.unscoped:
        return []
    rows = await db.execute(
        _attendance_select(ctx, Section.id, SchoolClass.name, Section.name, Branch.name)
        .join(Section, Section.id == AttendanceRecord.section_id)
        .join(SchoolClass, SchoolClass.id == Section.class_id)
        .join(Branch, Branch.id == Section.branch_id)
        .group_by(Section.id, SchoolClass.name, Section.name, Branch.name)
    )
    # Only a user who sees several branches needs the branch name to tell classes apart.
    wide = ctx.user.branch_id is None
    out = [
        ClassAttendanceOut(
            section_id=sid,
            label=f"{cls} - {sec} · {branch}" if wide else f"{cls} - {sec}",
            present=int(present),
            marked=int(marked),
        )
        for sid, cls, sec, branch, marked, present in rows.all()
    ]
    return sorted(out, key=lambda c: (c.present / c.marked, c.label))[:_RECENT]


async def _holidays(db: AsyncSession, ctx: _Ctx) -> list[HolidayOut]:
    """The next holidays the user may see."""
    if ctx.unscoped:
        return []
    rows = await db.scalars(
        scope_holidays(select(Holiday), ctx.user)
        .where(Holiday.date >= ctx.day)
        .order_by(Holiday.date, Holiday.id)
        .limit(_RECENT)
    )
    return [HolidayOut(date=h.date, name=h.name) for h in rows]


async def _staff_attendance_today(db: AsyncSession, ctx: _Ctx) -> tuple[int, int]:
    """(present, marked) for active staff of the branch today. Half days count as marked, not
    present (they count half in the attendance module's percentages)."""
    if ctx.unscoped:
        return 0, 0
    stmt = scope_tenant(
        select(
            func.count(StaffAttendance.id),
            _present_sum(StaffAttendance.status, StaffStatus.PRESENT),
        )
        .select_from(StaffAttendance)
        .join(User, User.id == StaffAttendance.user_id),
        StaffAttendance,
        ctx.user,
    ).where(
        StaffAttendance.date == ctx.day,
        User.is_active.is_(True),
        User.role.in_(STAFF_ROLES),
    )
    marked, present = (await db.execute(stmt)).one()
    return int(present), int(marked)


def _enrolled_now() -> Any:
    """Enrolments of the student in the school's current academic year (correlated to Student)."""
    return (
        select(Enrollment.id)
        .join(AcademicYear, AcademicYear.id == Enrollment.academic_year_id)
        .where(
            Enrollment.student_id == Student.id,
            AcademicYear.school_id == Enrollment.school_id,
            AcademicYear.is_current.is_(True),
        )
    )


async def _not_enrolled(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(
        db,
        scope_students(select(func.count(Student.id)), ctx.user).where(
            Student.status == StudentStatus.ACTIVE,
            ~_enrolled_now().exists(),
        ),
    )


# ---- people and classes ----


async def _teachers(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(
        db,
        scope_tenant(select(func.count(User.id)), User, ctx.user).where(
            User.role == Role.TEACHER, User.is_active.is_(True)
        ),
    )


async def _classes(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(db, scope_tenant(select(func.count(SchoolClass.id)), SchoolClass, ctx.user))


async def _staff(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(
        db,
        scope_tenant(select(func.count(User.id)), User, ctx.user).where(
            User.role.in_(STAFF_ROLES), User.is_active.is_(True)
        ),
    )


async def _sections(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(db, scope_tenant(select(func.count(Section.id)), Section, ctx.user))


async def _absent_today(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(
        db,
        scope_students(
            select(func.count(AttendanceRecord.id))
            .select_from(AttendanceRecord)
            .join(Student, Student.id == AttendanceRecord.student_id),
            ctx.user,
        ).where(
            AttendanceRecord.date == ctx.day,
            AttendanceRecord.status == AttendanceStatus.ABSENT,
            Student.status == StudentStatus.ACTIVE,
        ),
    )


async def _people_stats(db: AsyncSession, ctx: _Ctx) -> list[StatOut]:
    """Head counts of the home page, shared by the owner, management and headmaster views."""
    stats: list[StatOut] = []
    if ctx.on("students"):
        stats.append(StatOut(key="students", value=await _students(db, ctx)))
    stats.append(StatOut(key="teachers", value=await _teachers(db, ctx)))
    stats.append(StatOut(key="staff", value=await _staff(db, ctx)))
    stats.append(StatOut(key="classes", value=await _classes(db, ctx)))
    stats.append(StatOut(key="sections", value=await _sections(db, ctx)))
    if ctx.on("students"):
        stats.append(StatOut(key="not_enrolled", value=await _not_enrolled(db, ctx)))
    return stats


# ---- recent activity ----


async def _activity(db: AsyncSession, ctx: _Ctx) -> list[ActivityOut]:
    """The latest work from the audit log, under the log viewer's own school and branch rule."""
    if ctx.unscoped:
        return []
    page = await audit_service.recent(db, ctx.user, _ACTIVITY_ACTIONS, _ACTIVITY)
    return [ActivityOut(id=e.id, action=e.action, actor_name=e.actor_name, at=e.at) for e in page]


# ---- admissions ----


async def _open_admissions(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(
        db,
        scope_admissions(select(func.count(AdmissionApplication.id)), ctx.user).where(
            AdmissionApplication.status.in_(_OPEN_ADMISSIONS)
        ),
    )


# ---- staff leave ----


def _leave_to_decide(ctx: _Ctx, *cols: Any) -> Any:
    """Leave requests waiting for this user's decision (the staff module's `may_decide` rule).
    Columns: `cols` of the request and its requester."""
    stmt = scope_leave_requests(
        select(*cols)
        .select_from(LeaveRequest)
        .join(User, User.id == LeaveRequest.user_id)
        .where(LeaveRequest.status == LeaveStatus.PENDING, LeaveRequest.user_id != ctx.user.id),
        ctx.owner or ctx.user,
    )
    if ctx.owner is not None:
        # Still the owner's decisions, only those of the chosen branch.
        return stmt.where(LeaveRequest.branch_id == ctx.user.branch_id)
    if ctx.user.role == Role.MANAGEMENT:
        return stmt.where(User.role != Role.MANAGEMENT)
    if ctx.user.role == Role.HEADMASTER:
        return stmt.where(User.role.in_(HEADMASTER_DECIDES))
    return stmt


async def _pending_leave(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(db, _leave_to_decide(ctx, func.count(LeaveRequest.id)))


async def _leave_waiting(db: AsyncSession, ctx: _Ctx) -> list[LeaveWaitingOut]:
    """The same requests, those starting soonest first."""
    if ctx.unscoped:
        return []
    rows = await db.execute(
        _leave_to_decide(ctx, LeaveRequest, User.full_name, LeaveType.name)
        .join(
            LeaveType,
            (LeaveType.id == LeaveRequest.leave_type_id)
            & (LeaveType.school_id == LeaveRequest.school_id),
        )
        .order_by(LeaveRequest.from_date, LeaveRequest.id)
        .limit(_RECENT)
    )
    return [
        LeaveWaitingOut(
            id=r.id,
            name=name,
            leave_type=leave_type,
            from_date=r.from_date,
            to_date=r.to_date,
            half_day=r.half_day,
        )
        for r, name, leave_type in rows.all()
    ]


async def _staff_away(db: AsyncSession, ctx: _Ctx) -> list[StaffAwayOut]:
    """Active staff marked absent, on leave or half day today."""
    if ctx.unscoped:
        return []
    rows = await db.execute(
        scope_tenant(
            select(User.id, User.full_name, User.role, StaffAttendance.status)
            .select_from(StaffAttendance)
            .join(User, User.id == StaffAttendance.user_id),
            StaffAttendance,
            ctx.user,
        )
        .where(
            StaffAttendance.date == ctx.day,
            StaffAttendance.status != StaffStatus.PRESENT,
            User.is_active.is_(True),
            User.role.in_(STAFF_ROLES),
        )
        .order_by(User.full_name, User.id)
    )
    return [
        StaffAwayOut(id=i, name=name, role=role.value, status=status_.value)
        for i, name, role, status_ in rows.all()
    ]


# ---- fees ----


async def _collected_today(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(
        db,
        scope_fees(
            select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
                Payment.status == PaymentStatus.RECEIVED,
                Payment.paid_on == ctx.day,
            ),
            Payment,
            ctx.user,
        ),
    )


async def _dues(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    m = _Money()
    return await _count(
        db,
        scope_fees(
            m.base(_due_sum(m)).where(Invoice.status_cancelled.is_(False)),
            Invoice,
            ctx.user,
        ),
    )


async def _overdue_invoices(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    m = _Money()
    return await _count(
        db,
        scope_fees(
            m.base(func.count(Invoice.id)).where(
                Invoice.status_cancelled.is_(False),
                m.balance > 0,
                Invoice.due_date < ctx.day,
            ),
            Invoice,
            ctx.user,
        ),
    )


async def _fee_summary(db: AsyncSession, ctx: _Ctx) -> FeeSummaryOut:
    """Billed, collected and overdue over the same invoices as the "fees due" figure."""
    if ctx.unscoped:
        return FeeSummaryOut(billed_paise=0, collected_paise=0, overdue_paise=0)
    m = _Money()
    overdue = case(((m.balance > 0) & (Invoice.due_date < ctx.day), m.balance), else_=0)
    billed, due, late = (
        await db.execute(
            scope_fees(
                m.base(
                    func.coalesce(func.sum(m.billed), 0),
                    _due_sum(m),
                    func.coalesce(func.sum(overdue), 0),
                ).where(Invoice.status_cancelled.is_(False)),
                Invoice,
                ctx.user,
            )
        )
    ).one()
    return FeeSummaryOut(
        billed_paise=int(billed),
        collected_paise=max(int(billed) - int(due), 0),
        overdue_paise=int(late),
    )


async def _fee_months(db: AsyncSession, ctx: _Ctx) -> list[FeeMonthOut]:
    """Money received in each of the last months, oldest first; a month without any shows zero."""
    months: list[date] = [ctx.day.replace(day=1)]
    while len(months) < _FEE_MONTHS:
        months.insert(0, (months[0] - timedelta(days=1)).replace(day=1))
    totals = {m.strftime("%Y-%m"): 0 for m in months}
    if not ctx.unscoped:
        rows = await db.execute(
            scope_fees(
                select(Payment.paid_on, func.sum(Payment.amount_paise))
                .where(
                    Payment.status == PaymentStatus.RECEIVED,
                    Payment.paid_on >= months[0],
                    Payment.paid_on <= ctx.day,
                )
                .group_by(Payment.paid_on),
                Payment,
                ctx.user,
            )
        )
        # Added up per month here: month functions differ between PostgreSQL and SQLite.
        for paid_on, amount in rows.all():
            totals[paid_on.strftime("%Y-%m")] += int(amount)
    return [FeeMonthOut(month=m, amount_paise=v) for m, v in totals.items()]


async def _overdue_students(db: AsyncSession, ctx: _Ctx) -> list[OverdueStudentOut]:
    """Students with money past its due date, the largest amount first."""
    if ctx.unscoped:
        return []
    m = _Money()
    amount = func.sum(m.balance)
    rows = (
        await db.execute(
            scope_fees(
                m.base(
                    Student.id,
                    Student.first_name,
                    Student.last_name,
                    amount,
                    func.min(Invoice.due_date),
                    func.count(Invoice.id),
                )
                .where(
                    Invoice.status_cancelled.is_(False),
                    m.balance > 0,
                    Invoice.due_date < ctx.day,
                )
                .group_by(Student.id, Student.first_name, Student.last_name)
                .order_by(amount.desc(), Student.id)
                .limit(_RECENT),
                Invoice,
                ctx.user,
            )
        )
    ).all()
    labels: dict[int, str] = {}
    if rows and ctx.year is not None:
        found = await db.execute(
            scope_students(
                select(Student.id, SchoolClass.name, Section.name)
                .join(Enrollment, Enrollment.student_id == Student.id)
                .join(Section, Section.id == Enrollment.section_id)
                .join(SchoolClass, SchoolClass.id == Section.class_id),
                ctx.user,
            ).where(
                Enrollment.academic_year_id == ctx.year.id,
                Student.id.in_([r[0] for r in rows]),
            )
        )
        labels = {sid: f"{cls} - {sec}" for sid, cls, sec in found.all()}
    return [
        OverdueStudentOut(
            student_id=sid,
            name=_name(first, last or ""),
            class_label=labels.get(sid),
            amount_paise=int(total),
            since=since,
            invoices=int(n),
        )
        for sid, first, last, total, since, n in rows
    ]


async def _month_methods(db: AsyncSession, ctx: _Ctx) -> list[MethodTotalOut]:
    """Money received this month by payment method, the largest first."""
    if ctx.unscoped:
        return []
    rows = await db.execute(
        scope_fees(
            select(Payment.method, func.sum(Payment.amount_paise), func.count(Payment.id))
            .where(
                Payment.status == PaymentStatus.RECEIVED,
                Payment.paid_on >= ctx.day.replace(day=1),
                Payment.paid_on <= ctx.day,
            )
            .group_by(Payment.method),
            Payment,
            ctx.user,
        )
    )
    out = [
        MethodTotalOut(method=method.value, amount_paise=int(total), receipts=int(n))
        for method, total, n in rows.all()
    ]
    return sorted(out, key=lambda r: (-r.amount_paise, r.method))


async def _class_dues(db: AsyncSession, ctx: _Ctx) -> list[ClassDueOut]:
    """Unpaid balances by the class the student is in this year."""
    if ctx.unscoped or ctx.year is None:
        return []
    m = _Money()
    rows = await db.execute(
        scope_fees(
            m.base(SchoolClass.name, _due_sum(m))
            .join(
                Enrollment,
                (Enrollment.student_id == Student.id)
                & (Enrollment.academic_year_id == ctx.year.id),
            )
            .join(Section, Section.id == Enrollment.section_id)
            .join(SchoolClass, SchoolClass.id == Section.class_id)
            .where(Invoice.status_cancelled.is_(False))
            .group_by(SchoolClass.id, SchoolClass.name, SchoolClass.level)
            .order_by(SchoolClass.level, SchoolClass.id),
            Invoice,
            ctx.user,
        )
    )
    return [ClassDueOut(label=label, amount_paise=int(due)) for label, due in rows.all() if due]


async def _attention(db: AsyncSession, ctx: _Ctx) -> list[StatOut]:
    """Counts of work waiting today; the frontend lists only the ones above zero."""
    items: list[StatOut] = []
    if ctx.on("attendance"):
        unmarked = await _sections_to_mark(db, ctx)
        items.append(StatOut(key="sections_unmarked", value=len(unmarked)))
    if ctx.on("fees") and ctx.user.role in (Role.SCHOOL_OWNER, Role.MANAGEMENT):
        items.append(StatOut(key="overdue_invoices", value=await _overdue_invoices(db, ctx)))
    if ctx.on("admissions"):
        items.append(StatOut(key="open_admissions", value=await _open_admissions(db, ctx)))
    if ctx.on("staff"):
        items.append(StatOut(key="pending_leave", value=await _pending_leave(db, ctx)))
    return items


async def _recent_payments(db: AsyncSession, ctx: _Ctx) -> list[RecentPaymentOut]:
    if ctx.unscoped:
        return []
    rows = await db.execute(
        scope_fees(
            select(
                Payment.id,
                Payment.receipt_no,
                Student.first_name,
                Student.last_name,
                Payment.amount_paise,
                Payment.paid_on,
            )
            .join(Student, Student.id == Payment.student_id)
            .where(Payment.status == PaymentStatus.RECEIVED),
            Payment,
            ctx.user,
        )
        .order_by(Payment.paid_on.desc(), Payment.id.desc())
        .limit(_RECENT)
    )
    return [
        RecentPaymentOut(
            id=pid,
            label=f"{receipt} - {_name(first, last)}",
            amount_paise=int(amount),
            date=paid_on,
        )
        for pid, receipt, first, last, amount, paid_on in rows.all()
    ]


# ---- sections to mark ----


def _has_active_students(year_id: int) -> Any:
    """The section has at least one active student enrolled in the year (correlated to Section)."""
    return (
        select(Enrollment.id)
        .join(Student, Student.id == Enrollment.student_id)
        .where(
            Enrollment.section_id == Section.id,
            Enrollment.academic_year_id == year_id,
            Student.status == StudentStatus.ACTIVE,
        )
        .exists()
    )


def _marked_today(day: date) -> Any:
    return (
        select(AttendanceRecord.id)
        .where(AttendanceRecord.section_id == Section.id, AttendanceRecord.date == day)
        .exists()
    )


async def _sections_to_mark(db: AsyncSession, ctx: _Ctx) -> list[int]:
    """Ids of the sections with active students and no attendance today, on a working day."""
    if ctx.unscoped or ctx.year is None:
        return []
    if not await _is_working_day(db, ctx.user, ctx.day):
        return []
    stmt = scope_tenant(select(Section.id), Section, ctx.user).where(
        _has_active_students(ctx.year.id), ~_marked_today(ctx.day)
    )
    return list(await db.scalars(stmt))


async def _registers(db: AsyncSession, ctx: _Ctx, *, teacher_only: bool) -> list[RegisterOut]:
    """Today's attendance per section with active students. A teacher with a timetable sees only
    the sections on it."""
    if ctx.unscoped or ctx.year is None:
        return []
    year_id = ctx.year.id
    stmt = scope_tenant(
        select(Section.id, SchoolClass.name, Section.name, func.count(Student.id))
        .join(SchoolClass, SchoolClass.id == Section.class_id)
        .join(Enrollment, Enrollment.section_id == Section.id)
        .join(Student, Student.id == Enrollment.student_id),
        Section,
        ctx.user,
    ).where(Enrollment.academic_year_id == year_id, Student.status == StudentStatus.ACTIVE)
    if teacher_only:
        stmt = stmt.where(
            Section.id.in_(
                select(TimetableEntry.section_id).where(
                    TimetableEntry.teacher_id == ctx.user.id,
                    TimetableEntry.academic_year_id == year_id,
                    TimetableEntry.branch_id == ctx.user.branch_id,
                )
            )
        )
    sections = (
        await db.execute(
            stmt.group_by(Section.id, SchoolClass.name, SchoolClass.level, Section.name).order_by(
                SchoolClass.level, Section.name, Section.id
            )
        )
    ).all()
    today_rows = await db.execute(
        _attendance_select(ctx, AttendanceRecord.section_id).group_by(AttendanceRecord.section_id)
    )
    taken = {sid: (int(marked), int(present)) for sid, marked, present in today_rows.all()}
    return [
        RegisterOut(
            section_id=sid,
            label=f"{cls} - {sec}",
            students=int(n),
            marked=taken.get(sid, (0, 0))[0],
            present=taken.get(sid, (0, 0))[1],
        )
        for sid, cls, sec, n in sections
    ]


async def _week_load(db: AsyncSession, ctx: _Ctx) -> list[WeekdayLoadOut]:
    """The teacher's periods per weekday: Monday to Saturday, and Sunday only if it has any."""
    user = ctx.user
    if ctx.unscoped or ctx.year is None:
        return []
    rows = await db.execute(
        select(TimetableEntry.weekday, func.count(TimetableEntry.id))
        .where(
            TimetableEntry.school_id == user.school_id,
            TimetableEntry.branch_id == user.branch_id,
            TimetableEntry.teacher_id == user.id,
            TimetableEntry.academic_year_id == ctx.year.id,
        )
        .group_by(TimetableEntry.weekday)
    )
    load = {int(day): int(n) for day, n in rows.all()}
    if not load:
        return []
    days = range(1, 8 if 7 in load else 7)
    return [WeekdayLoadOut(weekday=d, periods=load.get(d, 0)) for d in days]


# ---- office (clerk) ----


async def _pipeline(db: AsyncSession, ctx: _Ctx) -> list[StatOut]:
    """Admission applications by status, in the order an application moves."""
    counts: dict[ApplicationStatus, int] = {}
    if not ctx.unscoped:
        rows = await db.execute(
            scope_admissions(
                select(AdmissionApplication.status, func.count(AdmissionApplication.id)),
                ctx.user,
            ).group_by(AdmissionApplication.status)
        )
        counts = {status_: int(n) for status_, n in rows.all()}
    return [StatOut(key=s.value, value=counts.get(s, 0)) for s in ApplicationStatus]


async def _enquiries(db: AsyncSession, ctx: _Ctx) -> list[EnquiryOut]:
    """Open applications, the longest waiting first."""
    if ctx.unscoped:
        return []
    rows = await db.execute(
        scope_admissions(
            select(AdmissionApplication, SchoolClass.name).outerjoin(
                SchoolClass, SchoolClass.id == AdmissionApplication.class_id
            ),
            ctx.user,
        )
        .where(AdmissionApplication.status.in_(_OPEN_ADMISSIONS))
        .order_by(AdmissionApplication.created_at, AdmissionApplication.id)
        .limit(_RECENT)
    )
    return [
        EnquiryOut(
            id=a.id,
            name=_name(a.first_name, a.last_name),
            class_name=class_name,
            status=a.status.value,
            date=_ist_date(a.created_at),
        )
        for a, class_name in rows.all()
    ]


async def _class_strength(db: AsyncSession, ctx: _Ctx) -> list[ClassStrengthOut]:
    """Active students per class in the current academic year."""
    if ctx.unscoped or ctx.year is None:
        return []
    rows = await db.execute(
        scope_students(
            select(SchoolClass.name, func.count(Student.id))
            .select_from(Student)
            .join(Enrollment, Enrollment.student_id == Student.id)
            .join(Section, Section.id == Enrollment.section_id)
            .join(SchoolClass, SchoolClass.id == Section.class_id),
            ctx.user,
        )
        .where(Enrollment.academic_year_id == ctx.year.id, Student.status == StudentStatus.ACTIVE)
        .group_by(SchoolClass.id, SchoolClass.name, SchoolClass.level)
        .order_by(SchoolClass.level, SchoolClass.id)
    )
    return [ClassStrengthOut(label=label, students=int(n)) for label, n in rows.all()]


async def _certificates_month(db: AsyncSession, ctx: _Ctx) -> int:
    if ctx.unscoped:
        return 0
    return await _count(
        db,
        scope_certificates(select(func.count(Certificate.id)), ctx.user).where(
            Certificate.status == CertificateStatus.ISSUED,
            Certificate.issued_on >= ctx.day.replace(day=1),
            Certificate.issued_on <= ctx.day,
        ),
    )


async def _recent_certificates(db: AsyncSession, ctx: _Ctx) -> list[IssuedCertificateOut]:
    if ctx.unscoped:
        return []
    rows = await db.execute(
        scope_certificates(
            select(Certificate, Student.first_name, Student.last_name).join(
                Student,
                (Student.id == Certificate.student_id)
                & (Student.school_id == Certificate.school_id),
            ),
            ctx.user,
        )
        .where(Certificate.status == CertificateStatus.ISSUED)
        .order_by(Certificate.issued_on.desc(), Certificate.id.desc())
        .limit(_RECENT)
    )
    return [
        IssuedCertificateOut(
            id=c.id, type=c.type.value, name=_name(first, last or ""), date=c.issued_on
        )
        for c, first, last in rows.all()
    ]


# ---- branches (owner: every branch of the school; management: own branch) ----


async def _branches(db: AsyncSession, ctx: _Ctx) -> list[DashboardBranchOut]:
    if ctx.unscoped:
        return []
    user = ctx.user
    branches = list(await db.scalars(scope_branches(select(Branch), user).order_by(Branch.id)))
    if not branches:
        return []

    students: dict[int, int] = {}
    attendance: dict[int, tuple[int, int]] = {}  # branch -> (present, marked)
    dues: dict[int, int] = {}
    if ctx.on("students"):
        rows = await db.execute(
            scope_students(select(Student.branch_id, func.count(Student.id)), user)
            .where(Student.status == StudentStatus.ACTIVE)
            .group_by(Student.branch_id)
        )
        students = {bid: int(n) for bid, n in rows.all()}
    if ctx.on("attendance"):
        rows = await db.execute(
            _attendance_select(ctx, Student.branch_id).group_by(Student.branch_id)
        )
        attendance = {bid: (int(p), int(m)) for bid, m, p in rows.all()}
    if ctx.on("fees"):
        m = _Money()
        rows = await db.execute(
            scope_fees(
                m.base(Invoice.branch_id, _due_sum(m))
                .where(Invoice.status_cancelled.is_(False))
                .group_by(Invoice.branch_id),
                Invoice,
                user,
            )
        )
        dues = {bid: int(v) for bid, v in rows.all()}

    out: list[DashboardBranchOut] = []
    for b in branches:
        present, marked = attendance.get(b.id, (0, 0))
        out.append(
            DashboardBranchOut(
                id=b.id,
                name=b.name,
                students=students.get(b.id, 0),
                present_today=present,
                marked_today=marked,
                due_paise=dues.get(b.id, 0),
            )
        )
    return out


# ---- children (parent and student) ----


async def _children(db: AsyncSession, ctx: _Ctx) -> list[ChildOut]:
    user = ctx.user
    if not ctx.on("students"):
        return []
    students = list(
        await db.scalars(
            scope_students(select(Student), user)
            .where(Student.status == StudentStatus.ACTIVE)
            .order_by(Student.first_name, Student.last_name, Student.id)
        )
    )
    if ctx.only_branch is not None:
        students = [s for s in students if s.branch_id == ctx.only_branch]
    if not students:
        return []
    ids = [s.id for s in students]
    year = ctx.year
    # Family visibility switches, as in attendance.student_attendance and fees.student_fees.
    show_att = ctx.on("attendance") and await settings_service.get_bool(
        db, "portal.parent_sees_attendance", school_id=user.school_id
    )
    show_fees = ctx.on("fees") and await settings_service.get_bool(
        db, "portal.parent_sees_fees", school_id=user.school_id
    )

    # Class label and section for the current year.
    placements: dict[int, tuple[str | None, int | None]] = {}
    if year is not None:
        placement_rows = await db.execute(
            select(Enrollment.student_id, SchoolClass.name, Section.id, Section.name)
            .join(SchoolClass, SchoolClass.id == Enrollment.class_id)
            .outerjoin(Section, Section.id == Enrollment.section_id)
            .where(Enrollment.student_id.in_(ids), Enrollment.academic_year_id == year.id)
        )
        for sid, cls, sec_id, sec_name in placement_rows.all():
            label = cls if sec_name is None else f"{cls} - {sec_name}"
            placements[sid] = (label, sec_id)

    percent: dict[int, int | None] = {}
    today_status: dict[int, AttendanceStatus] = {}
    if show_att:
        if year is not None:
            pct_rows = await db.execute(
                select(
                    AttendanceRecord.student_id,
                    func.count(AttendanceRecord.id),
                    _present_sum(AttendanceRecord.status, AttendanceStatus.PRESENT),
                )
                .where(
                    AttendanceRecord.student_id.in_(ids),
                    AttendanceRecord.academic_year_id == year.id,
                )
                .group_by(AttendanceRecord.student_id)
            )
            percent = {sid: _pct(int(p), int(m)) for sid, m, p in pct_rows.all()}
        status_rows = await db.execute(
            select(AttendanceRecord.student_id, AttendanceRecord.status).where(
                AttendanceRecord.student_id.in_(ids), AttendanceRecord.date == ctx.day
            )
        )
        today_status = {sid: st for sid, st in status_rows.all()}

    dues: dict[int, int] = {}
    due_dates: dict[int, date] = {}
    if show_fees:
        m = _Money()
        due_rows = await db.execute(
            m.base(Invoice.student_id, _due_sum(m))
            .where(Invoice.student_id.in_(ids), Invoice.status_cancelled.is_(False))
            .group_by(Invoice.student_id)
        )
        dues = {sid: int(v) for sid, v in due_rows.all()}
        date_rows = await db.execute(
            m.base(Invoice.student_id, func.min(Invoice.due_date))
            .where(
                Invoice.student_id.in_(ids),
                Invoice.status_cancelled.is_(False),
                m.balance > 0,
            )
            .group_by(Invoice.student_id)
        )
        due_dates = {sid: day for sid, day in date_rows.all()}

    # Open homework of each child's section (the homework module's family rule: the child's
    # current-year section, the child's branch, due on or after today).
    open_homework: dict[tuple[int, int], int] = {}
    if ctx.on("homework") and year is not None:
        section_ids = {sec for _, sec in placements.values() if sec is not None}
        if section_ids:
            hw_rows = await db.execute(
                select(Homework.section_id, Homework.branch_id, func.count(Homework.id))
                .where(
                    Homework.school_id == user.school_id,
                    Homework.academic_year_id == year.id,
                    Homework.section_id.in_(section_ids),
                    Homework.due_date >= ctx.day,
                )
                .group_by(Homework.section_id, Homework.branch_id)
            )
            open_homework = {(sec, br): int(n) for sec, br, n in hw_rows.all()}

    show_timetable = ctx.on("timetable") and year is not None
    show_results = (
        ctx.on("exams")
        and year is not None
        and await settings_service.get_bool(
            db, "portal.parent_sees_results", school_id=user.school_id
        )
    )

    branch_rows = await db.execute(
        select(Branch.id, Branch.name).where(
            Branch.school_id == user.school_id, Branch.id.in_({s.branch_id for s in students})
        )
    )
    branch_names = {bid: name for bid, name in branch_rows.all()}
    roll_numbers: dict[int, int | None] = {}
    if year is not None:
        roll_rows = await db.execute(
            select(Enrollment.student_id, Enrollment.roll_no).where(
                Enrollment.student_id.in_(ids), Enrollment.academic_year_id == year.id
            )
        )
        roll_numbers = {sid: roll for sid, roll in roll_rows.all()}

    out: list[ChildOut] = []
    for s in students:
        class_label, section_id = placements.get(s.id, (None, None))
        homework_count: int | None = None
        if ctx.on("homework"):
            homework_count = open_homework.get((section_id, s.branch_id), 0) if section_id else 0
        out.append(
            ChildOut(
                student_id=s.id,
                name=_name(s.first_name, s.last_name),
                class_label=class_label,
                attendance_percent=percent.get(s.id) if show_att else None,
                today_status=today_status.get(s.id) if show_att else None,
                fees_due_paise=dues.get(s.id, 0) if show_fees else None,
                homework_count=homework_count,
                fees_due_date=due_dates.get(s.id),
                lessons=await _lessons_today(db, ctx, s, section_id) if show_timetable else None,
                results_shown=show_results,
                latest_result=await _latest_result(db, ctx, s.id) if show_results else None,
                roll_no=roll_numbers.get(s.id),
                branch_name=branch_names.get(s.branch_id),
                attendance=await _child_attendance(db, ctx, s.id) if show_att else None,
                fees=await _child_fees(db, ctx, s.id) if show_fees else None,
            )
        )
    return out


async def _lessons_today(
    db: AsyncSession, ctx: _Ctx, student: Student, section_id: int | None
) -> list[LessonOut]:
    """Today's lessons of the child's own section (the timetable module's family rule)."""
    if section_id is None or ctx.year is None:
        return []
    rows = await db.execute(
        select(TimetableEntry.id, PeriodSlot.start_time, PeriodSlot.end_time, Subject.name)
        .join(PeriodSlot, PeriodSlot.id == TimetableEntry.period_id)
        .join(Subject, Subject.id == TimetableEntry.subject_id)
        .where(
            TimetableEntry.school_id == student.school_id,
            TimetableEntry.branch_id == student.branch_id,
            TimetableEntry.section_id == section_id,
            TimetableEntry.academic_year_id == ctx.year.id,
            TimetableEntry.weekday == ctx.day.isoweekday(),
        )
        .order_by(PeriodSlot.sequence)
    )
    return [
        LessonOut(id=i, start=start, end=end, subject=subject)
        for i, start, end, subject in rows.all()
    ]


async def _child_attendance(
    db: AsyncSession, ctx: _Ctx, student_id: int
) -> ChildAttendanceOut | None:
    """Through the attendance module, so its family rules apply."""
    if ctx.year is None:
        return None
    start = max(ctx.year.start_date, ctx.day - timedelta(days=364))
    if start > ctx.day:
        return None
    found = await student_attendance(db, ctx.user, student_id, start, ctx.day)
    months: dict[str, list[int]] = {}
    for record in found.records:
        tally = months.setdefault(record.date.strftime("%Y-%m"), [0, 0])
        tally[0] += record.status == AttendanceStatus.PRESENT.value
        tally[1] += 1
    return ChildAttendanceOut(
        present=found.summary.present,
        absent=found.summary.absent,
        leave=found.summary.leave,
        months=[
            MonthAttendanceOut(month=month, present=present, marked=marked)
            for month, (present, marked) in sorted(months.items())
        ],
        days=[DayMarkOut(date=r.date, status=r.status, remark=r.remark) for r in found.records],
    )


async def _child_fees(db: AsyncSession, ctx: _Ctx, student_id: int) -> ChildFeesOut:
    """Through the fees module, so its family rules apply."""
    found = await student_fees(db, ctx.user, student_id)
    pending = sorted(
        (i for i in found.invoices if i.balance_paise > 0), key=lambda i: (i.due_date, i.id)
    )
    payments = sorted(
        (p for i in found.invoices for p in i.payments if p.status != PaymentStatus.REVERSED),
        key=lambda p: (p.paid_on, p.id),
        reverse=True,
    )
    return ChildFeesOut(
        billed_paise=found.summary.billed_paise,
        paid_paise=found.summary.paid_paise,
        pending=[
            ChildInvoiceOut(
                id=i.id, title=i.title, due_date=i.due_date, balance_paise=i.balance_paise
            )
            for i in pending[:_CHILD_ROWS]
        ],
        payments=[
            ChildPaymentOut(
                id=p.id, receipt_no=p.receipt_no, paid_on=p.paid_on, amount_paise=p.amount_paise
            )
            for p in payments[:_CHILD_ROWS]
        ],
    )


async def _latest_result(db: AsyncSession, ctx: _Ctx, student_id: int) -> LatestResultOut | None:
    """Taken from the report card itself, so families see only what it shows them."""
    if ctx.year is None:
        return None
    try:
        report = await results_service.build_report(
            db,
            ctx.user,
            student_id,
            ctx.year.id,
            include_unpublished=False,
            format_override=None,
        )
    except ApiError:
        return None  # not enrolled this year
    for term in reversed(report.terms):
        if term.total is not None:
            return LatestResultOut(
                term=term.name,
                percent=float(term.total),
                grade=term.grade,
                rank=term.rank,
                subjects=[
                    SubjectScoreOut(name=s.name, percent=float(s.percent), grade=s.grade)
                    for s in term.subjects
                    if s.percent is not None
                ],
            )
    return None


# ---- lessons and homework ----


async def _periods_today(db: AsyncSession, ctx: _Ctx) -> list[PeriodOut]:
    """The teacher's lessons of today, in order."""
    user = ctx.user
    if ctx.unscoped or ctx.year is None:
        return []
    rows = await db.execute(
        select(
            TimetableEntry.id,
            PeriodSlot.start_time,
            PeriodSlot.end_time,
            Subject.name,
            SchoolClass.name,
            Section.name,
        )
        .join(PeriodSlot, PeriodSlot.id == TimetableEntry.period_id)
        .join(Subject, Subject.id == TimetableEntry.subject_id)
        .join(Section, Section.id == TimetableEntry.section_id)
        .join(SchoolClass, SchoolClass.id == Section.class_id)
        .where(
            TimetableEntry.school_id == user.school_id,
            TimetableEntry.branch_id == user.branch_id,
            TimetableEntry.teacher_id == user.id,
            TimetableEntry.academic_year_id == ctx.year.id,
            TimetableEntry.weekday == ctx.day.isoweekday(),
        )
        .order_by(PeriodSlot.sequence)
    )
    return [
        PeriodOut(id=i, start=start, end=end, subject=subject, section=f"{cls} - {sec}")
        for i, start, end, subject, cls, sec in rows.all()
    ]


async def _homework_due(db: AsyncSession, ctx: _Ctx, *where: Any) -> list[HomeworkDueOut]:
    """Open homework matching `where`, the nearest due date first."""
    if ctx.year is None:
        return []
    rows = await db.execute(
        select(
            Homework.id,
            Homework.title,
            Subject.name,
            SchoolClass.name,
            Section.name,
            Homework.due_date,
        )
        .join(Subject, Subject.id == Homework.subject_id)
        .join(Section, Section.id == Homework.section_id)
        .join(SchoolClass, SchoolClass.id == Section.class_id)
        .where(
            Homework.school_id == ctx.user.school_id,
            Homework.academic_year_id == ctx.year.id,
            Homework.due_date >= ctx.day,
            *where,
        )
        .order_by(Homework.due_date, Homework.id)
        .limit(_RECENT)
    )
    return [
        HomeworkDueOut(id=i, title=title, subject=subject, section=f"{cls} - {sec}", due=due)
        for i, title, subject, cls, sec, due in rows.all()
    ]


async def _family_homework(db: AsyncSession, ctx: _Ctx) -> list[HomeworkDueOut]:
    """Homework of the sections the family's children are in (the module's family rule)."""
    if not ctx.on("homework") or ctx.year is None:
        return []
    stmt = scope_students(
        select(Enrollment.section_id)
        .select_from(Student)
        .join(Enrollment, Enrollment.student_id == Student.id),
        ctx.user,
    ).where(
        Student.status == StudentStatus.ACTIVE,
        Enrollment.academic_year_id == ctx.year.id,
        Enrollment.section_id.is_not(None),
    )
    if ctx.only_branch is not None:
        stmt = stmt.where(Student.branch_id == ctx.only_branch)
    return await _homework_due(db, ctx, Homework.section_id.in_(stmt))


# ---- role views ----


async def _platform_view(db: AsyncSession, user: User) -> DashboardOut:
    schools = await _count(db, select(func.count(School.id)))
    branches = await _count(db, select(func.count(Branch.id)))
    users = await _count(db, select(func.count(User.id)).where(User.is_active.is_(True)))
    return DashboardOut(
        role=user.role.value,
        stats=[
            StatOut(key="schools", value=schools),
            StatOut(key="branches", value=branches),
            StatOut(key="users", value=users),
        ],
    )


async def _admin_view(db: AsyncSession, ctx: _Ctx) -> DashboardOut:
    """School owner (whole school) and management (own branch)."""
    stats = await _people_stats(db, ctx)
    months = await _fee_months(db, ctx) if ctx.on("fees") else None
    if ctx.on("attendance"):
        present, marked = await _attendance_today(db, ctx)
        stats.append(StatOut(key="attendance_today", value=present, total=marked))
        stats.append(StatOut(key="absent_today", value=await _absent_today(db, ctx), total=marked))
        present, marked = await _staff_attendance_today(db, ctx)
        stats.append(StatOut(key="staff_attendance_today", value=present, total=marked))
    if months is not None:
        stats.append(StatOut(key="collected_today_paise", value=await _collected_today(db, ctx)))
        stats.append(StatOut(key="collected_month_paise", value=months[-1].amount_paise))
        stats.append(StatOut(key="dues_paise", value=await _dues(db, ctx)))
    if ctx.on("staff"):
        stats.append(StatOut(key="pending_leave", value=await _pending_leave(db, ctx)))
    return DashboardOut(
        role=ctx.user.role.value,
        stats=stats,
        branches=await _branches(db, ctx),
        fee_summary=await _fee_summary(db, ctx) if ctx.on("fees") else None,
        attention=await _attention(db, ctx),
        recent_payments=await _recent_payments(db, ctx) if ctx.on("fees") else None,
        class_attendance=await _class_attendance(db, ctx) if ctx.on("attendance") else None,
        holidays=await _holidays(db, ctx) if ctx.on("attendance") else None,
        attendance_trend=await _attendance_trend(db, ctx) if ctx.on("attendance") else None,
        fee_months=months,
        activity=await _activity(db, ctx),
    )


async def _headmaster_view(db: AsyncSession, ctx: _Ctx) -> DashboardOut:
    stats = await _people_stats(db, ctx)
    registers: list[RegisterOut] = []
    working_day = True
    if ctx.on("attendance"):
        present, marked = await _attendance_today(db, ctx)
        stats.append(StatOut(key="attendance_today", value=present, total=marked))
        present, marked = await _staff_attendance_today(db, ctx)
        stats.append(StatOut(key="staff_attendance_today", value=present, total=marked))
        working_day = await _is_working_day(db, ctx.user, ctx.day)
        if working_day:
            registers = await _registers(db, ctx, teacher_only=False)
        unmarked = sum(1 for r in registers if not r.marked)
        stats.append(StatOut(key="sections_unmarked", value=unmarked))
    if ctx.on("admissions"):
        stats.append(StatOut(key="open_admissions", value=await _open_admissions(db, ctx)))
    if ctx.on("staff"):
        stats.append(StatOut(key="pending_leave", value=await _pending_leave(db, ctx)))
    return DashboardOut(
        role=ctx.user.role.value,
        stats=stats,
        registers=registers if ctx.on("attendance") else None,
        working_day=working_day,
        leave_waiting=await _leave_waiting(db, ctx) if ctx.on("staff") else None,
        staff_away=await _staff_away(db, ctx) if ctx.on("attendance") else None,
        enquiries=await _enquiries(db, ctx) if ctx.on("admissions") else None,
        holidays=await _holidays(db, ctx) if ctx.on("attendance") else None,
        attendance_trend=await _attendance_trend(db, ctx) if ctx.on("attendance") else None,
    )


async def _teacher_view(db: AsyncSession, ctx: _Ctx) -> DashboardOut:
    user = ctx.user
    own_sections = 0
    periods_today = 0
    open_homework = 0
    has_entries = False
    registers: list[RegisterOut] = []
    working_day = True
    if not ctx.unscoped and ctx.year is not None:
        year_id = ctx.year.id
        # The teacher's sections come from their timetable entries of this year and branch.
        # Without any entries, every unmarked section of the branch is listed instead.
        sections_n, entries_n = (
            await db.execute(
                select(
                    func.count(distinct(TimetableEntry.section_id)),
                    func.count(TimetableEntry.id),
                ).where(
                    TimetableEntry.teacher_id == user.id,
                    TimetableEntry.academic_year_id == year_id,
                    TimetableEntry.branch_id == user.branch_id,
                )
            )
        ).one()
        has_entries = entries_n > 0
        if has_entries:
            own_sections = int(sections_n)
            periods_today = int(
                await db.scalar(
                    select(func.count(TimetableEntry.id)).where(
                        TimetableEntry.teacher_id == user.id,
                        TimetableEntry.academic_year_id == year_id,
                        TimetableEntry.branch_id == user.branch_id,
                        TimetableEntry.weekday == ctx.day.isoweekday(),
                    )
                )
                or 0
            )
        if ctx.on("attendance"):
            working_day = await _is_working_day(db, user, ctx.day)
            if working_day:
                registers = await _registers(db, ctx, teacher_only=has_entries)
        if ctx.on("homework"):
            open_homework = await _count(
                db,
                scope_exams(select(func.count(Homework.id)), Homework, user).where(
                    Homework.teacher_id == user.id,
                    Homework.due_date >= ctx.day,
                ),
            )

    stats: list[StatOut] = []
    if ctx.on("timetable"):
        stats.append(StatOut(key="my_sections", value=own_sections))
    if ctx.on("attendance"):
        unmarked = sum(1 for r in registers if not r.marked)
        stats.append(StatOut(key="sections_unmarked", value=unmarked))
    if ctx.on("timetable"):
        stats.append(StatOut(key="my_periods_today", value=periods_today))
    if ctx.on("homework"):
        stats.append(StatOut(key="my_homework", value=open_homework))
    homework = None
    if ctx.on("homework"):
        homework = (
            []
            if ctx.unscoped
            else await _homework_due(
                db, ctx, Homework.teacher_id == user.id, Homework.branch_id == user.branch_id
            )
        )
    return DashboardOut(
        role=user.role.value,
        stats=stats,
        registers=registers if ctx.on("attendance") else None,
        working_day=working_day,
        week_load=await _week_load(db, ctx) if ctx.on("timetable") else None,
        periods=await _periods_today(db, ctx) if ctx.on("timetable") else None,
        homework=homework,
        holidays=await _holidays(db, ctx) if ctx.on("attendance") else None,
    )


async def _accountant_view(db: AsyncSession, ctx: _Ctx) -> DashboardOut:
    if not ctx.on("fees"):
        return DashboardOut(role=ctx.user.role.value, stats=[])
    methods = await _month_methods(db, ctx)
    stats = [
        StatOut(key="collected_today_paise", value=await _collected_today(db, ctx)),
        StatOut(key="collected_month_paise", value=sum(r.amount_paise for r in methods)),
        StatOut(key="dues_paise", value=await _dues(db, ctx)),
        StatOut(key="overdue_invoices", value=await _overdue_invoices(db, ctx)),
    ]
    return DashboardOut(
        role=ctx.user.role.value,
        stats=stats,
        recent_payments=await _recent_payments(db, ctx),
        fee_summary=await _fee_summary(db, ctx),
        fee_months=await _fee_months(db, ctx),
        overdue_students=await _overdue_students(db, ctx),
        month_methods=methods,
        class_dues=await _class_dues(db, ctx),
    )


async def _clerk_view(db: AsyncSession, ctx: _Ctx) -> DashboardOut:
    stats: list[StatOut] = []
    if ctx.on("students"):
        stats.append(StatOut(key="students", value=await _students(db, ctx)))
    if ctx.on("admissions"):
        stats.append(StatOut(key="open_admissions", value=await _open_admissions(db, ctx)))
    if ctx.on("students"):
        stats.append(StatOut(key="not_enrolled", value=await _not_enrolled(db, ctx)))
    # Certificates are part of the "extras" module.
    if ctx.on("extras"):
        stats.append(StatOut(key="certificates_month", value=await _certificates_month(db, ctx)))
    return DashboardOut(
        role=ctx.user.role.value,
        stats=stats,
        pipeline=await _pipeline(db, ctx) if ctx.on("admissions") else None,
        enquiries=await _enquiries(db, ctx) if ctx.on("admissions") else None,
        class_strength=await _class_strength(db, ctx) if ctx.on("students") else None,
        certificates=await _recent_certificates(db, ctx) if ctx.on("extras") else None,
        holidays=await _holidays(db, ctx) if ctx.on("attendance") else None,
    )


async def _family_view(db: AsyncSession, ctx: _Ctx) -> DashboardOut:
    return DashboardOut(
        role=ctx.user.role.value,
        stats=[],
        children=await _children(db, ctx),
        homework=await _family_homework(db, ctx) if ctx.on("homework") else None,
        holidays=await _holidays(db, ctx) if ctx.on("attendance") else None,
    )


async def dashboard(
    db: AsyncSession, user: User, *, only_branch: int | None = None, owner: User | None = None
) -> DashboardOut:
    """The dashboard of `user`: the shape and figures depend on their role."""
    if user.role == Role.SUPER_ADMIN:
        return await _platform_view(db, user)
    school_id = user.school_id
    features = (
        await settings_service.school_features(db, school_id) if school_id is not None else {}
    )
    year = await _current_year(db, school_id) if school_id is not None else None
    ctx = _Ctx(
        user=user,
        day=today(),
        features=features,
        year=year,
        only_branch=only_branch,
        owner=owner,
    )
    if user.role in (Role.SCHOOL_OWNER, Role.MANAGEMENT):
        return await _admin_view(db, ctx)
    if user.role == Role.HEADMASTER:
        return await _headmaster_view(db, ctx)
    if user.role == Role.TEACHER:
        return await _teacher_view(db, ctx)
    if user.role == Role.ACCOUNTANT:
        return await _accountant_view(db, ctx)
    if user.role == Role.CLERK:
        return await _clerk_view(db, ctx)
    if user.role in (Role.PARENT, Role.STUDENT):
        return await _family_view(db, ctx)
    return DashboardOut(role=user.role.value)


async def branch_dashboard(db: AsyncSession, owner: User, branch_id: int) -> DashboardOut:
    """The school owner's dashboard narrowed to one branch of their own school. The figures are
    exactly what that branch's management is allowed to see, so no second scoping rule exists."""
    if owner.role != Role.SCHOOL_OWNER:
        raise ApiError(status.HTTP_403_FORBIDDEN, "Not allowed", "forbidden")
    found = await db.scalar(
        select(Branch.id).where(Branch.id == branch_id, Branch.school_id == owner.school_id)
    )
    if found is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "Branch not found", "not_found")
    # Never added to the session: it only carries the scope.
    stand_in = User(
        id=owner.id,
        school_id=owner.school_id,
        branch_id=branch_id,
        role=Role.MANAGEMENT,
        full_name=owner.full_name,
    )
    out = await dashboard(db, stand_in, owner=owner)
    out.role = owner.role.value
    return out


# ---- viewing the dashboard of someone lower in the school ----

_FAMILY = frozenset({Role.PARENT, Role.STUDENT})
# Whose dashboards each role may open. A headmaster's staff are those whose leave they decide.
_VIEWS: dict[Role, frozenset[Role]] = {
    Role.SCHOOL_OWNER: frozenset(
        {Role.MANAGEMENT, Role.HEADMASTER, Role.TEACHER, Role.ACCOUNTANT, Role.CLERK}
    )
    | _FAMILY,
    Role.MANAGEMENT: frozenset({Role.HEADMASTER, Role.TEACHER, Role.ACCOUNTANT, Role.CLERK})
    | _FAMILY,
    Role.HEADMASTER: HEADMASTER_DECIDES | _FAMILY,
}
_PEOPLE_LIMIT = 50


def _viewable(actor: User, role: Role) -> Any:
    """Active users of `role` that `actor` may view: their school, and for a branch-level actor
    their branch only (families: those with a child in it)."""
    if role not in _VIEWS.get(actor.role, frozenset()) or actor.school_id is None:
        raise ApiError(status.HTTP_403_FORBIDDEN, "Not allowed", "forbidden")
    stmt = (
        select(User, Branch.name)
        .outerjoin(Branch, Branch.id == User.branch_id)
        .where(User.school_id == actor.school_id, User.role == role, User.is_active.is_(True))
    )
    if actor.role == Role.SCHOOL_OWNER:
        return stmt
    if actor.branch_id is None:
        return stmt.where(false())
    if role not in _FAMILY:
        return stmt.where(User.branch_id == actor.branch_id)
    in_branch = (Student.school_id == actor.school_id) & (Student.branch_id == actor.branch_id)
    if role == Role.STUDENT:
        return stmt.where(User.id.in_(select(Student.user_id).where(in_branch)))
    return stmt.where(
        User.id.in_(
            select(Guardian.user_id)
            .join(Student, Student.id == Guardian.student_id)
            .where(in_branch)
        )
    )


async def viewable_people(
    db: AsyncSession, actor: User, role: Role, q: str
) -> list[ViewablePersonOut]:
    stmt = _viewable(actor, role)
    if q:
        stmt = stmt.where(User.full_name.icontains(q, autoescape=True))
    rows = await db.execute(stmt.order_by(User.full_name, User.id).limit(_PEOPLE_LIMIT))
    return [ViewablePersonOut(id=u.id, name=u.full_name, branch_name=b) for u, b in rows.all()]


async def view_as(db: AsyncSession, actor: User, role: Role, user_id: int) -> DashboardOut:
    """The dashboard exactly as that person gets it, never wider than the viewer's own scope."""
    row = (await db.execute(_viewable(actor, role).where(User.id == user_id))).first()
    if row is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "User not found", "not_found")
    only_branch = actor.branch_id if role in _FAMILY else None
    out = await dashboard(db, row[0], only_branch=only_branch)
    await audit_service.record(db, actor, "dashboard.viewed_as", "user", user_id, commit=True)
    return out
