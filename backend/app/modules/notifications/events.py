"""Turn school actions into in-app alerts, and the overdue-fee sweep.

Every hook runs after its action has been committed and in its own database session. A hook never
raises: a failure is logged by exception name only, and the action that triggered it is already
saved. Recipients are the active guardian logins and student logins of the students concerned.
No alert is made when the module is switched off, the school's switch for that alert is off, the
family portal switch that shows the data is off, or the recipient has muted that kind of alert.
"""

import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from functools import partial
from typing import Any, cast

from sqlalchemy import Table, and_, func, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.db.base import utcnow
from app.db.session import SessionLocal
from app.modules.academics.models import AcademicYear
from app.modules.exams.models import ExamMark
from app.modules.fees.models import Invoice, Payment, PaymentStatus
from app.modules.notices.models import TargetType
from app.modules.notifications.models import AlertEvent, AlertStatus, NotificationLog
from app.modules.schools.models import School
from app.modules.settings import service as settings_service
from app.modules.settings.models import UserPreference
from app.modules.students.models import Enrollment, Guardian, Student, StudentStatus
from app.modules.users.models import User

logger = logging.getLogger("app.notifications")

IST = timezone(timedelta(hours=5, minutes=30))  # no DST, so a fixed offset is exact
INSERT_CHUNK = 200  # rows per INSERT, to stay under the SQLite bind-parameter limit
FEE_DUE_REPEAT_DAYS = 7


@dataclass(frozen=True)
class Rule:
    setting: str  # school switch: True means alerts are on
    feature: str  # module switch for the school
    pref: str  # the recipient's own setting; "off" mutes this alert for them
    portal: str | None = None  # family portal switch that must also be on


RULES: dict[AlertEvent, Rule] = {
    AlertEvent.ATTENDANCE_ABSENT: Rule(
        "academic.attendance_absent_alerts",
        "attendance",
        "user.notify_attendance",
        "portal.parent_sees_attendance",
    ),
    AlertEvent.HOMEWORK: Rule("automation.homework", "homework", "user.notify_homework"),
    AlertEvent.NOTICE: Rule("automation.notices", "notices", "user.notify_notices"),
    AlertEvent.RESULT_PUBLISHED: Rule(
        "automation.results", "exams", "user.notify_results", "portal.parent_sees_results"
    ),
    AlertEvent.FEE_PAYMENT: Rule(
        "automation.fee_payment", "fees", "user.notify_fees", "portal.parent_sees_fees"
    ),
    AlertEvent.FEE_DUE: Rule(
        "automation.fee_due", "fees", "user.notify_fees", "portal.parent_sees_fees"
    ),
}

# (user id, student id, student's branch id, dedupe key)
Recipient = tuple[int, int | None, int | None, str]


def _today() -> date:
    return datetime.now(IST).date()


def absent_key(student_id: int, day: date) -> str:
    return f"attendance_absent:{student_id}:{day.isoformat()}"


async def _enabled(db: AsyncSession, school_id: int, event: AlertEvent) -> bool:
    rule = RULES[event]
    if not await settings_service.feature_enabled(db, school_id, rule.feature):
        return False
    if not await settings_service.get_bool(db, rule.setting, school_id=school_id):
        return False
    if rule.portal is not None and not await settings_service.get_bool(
        db, rule.portal, school_id=school_id
    ):
        return False
    return True


async def _families(
    db: AsyncSession, school_id: int, students: ColumnElement[bool]
) -> list[tuple[int, int, int]]:
    """(user id, student id, branch id) for the active guardian and student logins of the active
    students matched by `students`."""
    active = and_(Student.school_id == school_id, Student.status == StudentStatus.ACTIVE, students)
    guardian_rows = await db.execute(
        select(Guardian.user_id, Student.id, Student.branch_id)
        .select_from(Guardian)
        .join(Student, Student.id == Guardian.student_id)
        .join(User, User.id == Guardian.user_id)
        .where(
            active,
            Guardian.user_id.is_not(None),
            User.is_active.is_(True),
            User.school_id == school_id,
        )
    )
    own_rows = await db.execute(
        select(Student.user_id, Student.id, Student.branch_id)
        .select_from(Student)
        .join(User, User.id == Student.user_id)
        .where(active, Student.user_id.is_not(None), User.is_active.is_(True))
    )
    found = {(u, s, b) for u, s, b in [*guardian_rows.all(), *own_rows.all()] if u is not None}
    return sorted(found)


async def _muted_users(db: AsyncSession, pref: str) -> set[int]:
    rows = await db.execute(
        select(UserPreference.user_id, UserPreference.value).where(UserPreference.key == pref)
    )
    return {user_id for user_id, value in rows.all() if value == "off"}


async def _insert(db: AsyncSession, values: list[dict[str, Any]]) -> int:
    """Insert alerts, skipping any (recipient, dedupe key) that already exists."""
    if not values:
        return 0
    dialect = db.get_bind().dialect.name
    insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
    created = 0
    for start in range(0, len(values), INSERT_CHUNK):
        stmt = (
            insert(cast(Table, NotificationLog.__table__))
            .values(values[start : start + INSERT_CHUNK])
            .on_conflict_do_nothing(index_elements=["recipient_user_id", "dedupe_key"])
        )
        result = cast(CursorResult[Any], await db.execute(stmt))
        created += result.rowcount or 0
    return created


async def _deliver(
    db: AsyncSession,
    event: AlertEvent,
    school_id: int,
    recipients: Sequence[Recipient],
    params: dict[str, Any],
) -> int:
    muted = await _muted_users(db, RULES[event].pref)
    now = utcnow()
    values = [
        {
            "school_id": school_id,
            "branch_id": branch_id,
            "recipient_user_id": user_id,
            "student_id": student_id,
            "event_type": event,
            "channel": "app",
            "dedupe_key": key,
            "params": params,
            "status": AlertStatus.SENT,
            "read_at": None,
            "created_at": now,
        }
        for user_id, student_id, branch_id, key in recipients
        if user_id not in muted
    ]
    return await _insert(db, values)


async def _run(label: str, work: Callable[[AsyncSession], Awaitable[int]]) -> int:
    """Run one hook in its own session and commit. Failures are logged and swallowed."""
    try:
        async with SessionLocal() as db:
            created = await work(db)
            await db.commit()
            return created
    except Exception as exc:
        logger.warning("alert hook %s failed: %s", label, type(exc).__name__)
        return 0


# ---------------------------------------------------------------- attendance


async def attendance_saved(
    school_id: int, day: date, *, marked: set[int], absent: set[int]
) -> None:
    """Called after a day's attendance sheet is saved (only for today).

    Students now absent get an alert (once per student and day; an earlier cancelled alert comes
    back). Students marked present again have their alert cancelled, so it is hidden from users.
    """
    await _run(
        "attendance",
        lambda db: _attendance(db, school_id, day, marked=marked, absent=absent),
    )


async def _attendance(
    db: AsyncSession, school_id: int, day: date, *, marked: set[int], absent: set[int]
) -> int:
    event = AlertEvent.ATTENDANCE_ABSENT
    present = marked - absent
    if present:
        await db.execute(
            update(NotificationLog)
            .where(
                NotificationLog.school_id == school_id,
                NotificationLog.event_type == event,
                NotificationLog.dedupe_key.in_([absent_key(s, day) for s in present]),
            )
            .values(status=AlertStatus.CANCELLED)
        )
    if not absent or not await _enabled(db, school_id, event):
        return 0
    keys = [absent_key(s, day) for s in absent]
    await db.execute(
        update(NotificationLog)
        .where(
            NotificationLog.school_id == school_id,
            NotificationLog.event_type == event,
            NotificationLog.dedupe_key.in_(keys),
            NotificationLog.status == AlertStatus.CANCELLED,
        )
        .values(status=AlertStatus.SENT, read_at=None, created_at=utcnow())
    )
    families = await _families(db, school_id, Student.id.in_(list(absent)))
    recipients = [(u, s, b, absent_key(s, day)) for u, s, b in families]
    return await _deliver(db, event, school_id, recipients, {"date": day.isoformat()})


# ------------------------------------------------------------------ homework


async def homework_created(
    *,
    school_id: int,
    homework_id: int,
    section_id: int,
    academic_year_id: int,
    title: str,
    subject: str,
    due_date: date,
) -> None:
    await _run(
        "homework",
        partial(
            _homework,
            school_id=school_id,
            homework_id=homework_id,
            section_id=section_id,
            academic_year_id=academic_year_id,
            title=title,
            subject=subject,
            due_date=due_date,
        ),
    )


async def _homework(
    db: AsyncSession,
    *,
    school_id: int,
    homework_id: int,
    section_id: int,
    academic_year_id: int,
    title: str,
    subject: str,
    due_date: date,
) -> int:
    event = AlertEvent.HOMEWORK
    if not await _enabled(db, school_id, event):
        return 0
    enrolled = select(Enrollment.student_id).where(
        Enrollment.school_id == school_id,
        Enrollment.section_id == section_id,
        Enrollment.academic_year_id == academic_year_id,
    )
    families = await _families(db, school_id, Student.id.in_(enrolled))
    recipients = [(u, s, b, f"homework:{homework_id}:{s}") for u, s, b in families]
    params = {"title": title, "subject": subject, "due_date": due_date.isoformat()}
    return await _deliver(db, event, school_id, recipients, params)


# ------------------------------------------------------------------- notices


def _placed(school_id: int, where: ColumnElement[bool]) -> Any:
    """Students placed in a class or section in the current academic year."""
    return (
        select(Enrollment.student_id)
        .join(AcademicYear, AcademicYear.id == Enrollment.academic_year_id)
        .where(
            Enrollment.school_id == school_id,
            AcademicYear.school_id == school_id,
            AcademicYear.is_current.is_(True),
            where,
        )
    )


async def notice_created(
    *,
    school_id: int,
    notice_id: int,
    target: TargetType,
    branch_id: int | None,
    class_id: int | None,
    section_id: int | None,
    title: str,
) -> None:
    await _run(
        "notice",
        partial(
            _notice,
            school_id=school_id,
            notice_id=notice_id,
            target=target,
            branch_id=branch_id,
            class_id=class_id,
            section_id=section_id,
            title=title,
        ),
    )


async def _notice(
    db: AsyncSession,
    *,
    school_id: int,
    notice_id: int,
    target: TargetType,
    branch_id: int | None,
    class_id: int | None,
    section_id: int | None,
    title: str,
) -> int:
    event = AlertEvent.NOTICE
    if not await _enabled(db, school_id, event):
        return 0
    audience: ColumnElement[bool]
    if target == TargetType.SCHOOL:
        audience = Student.id.is_not(None)
    elif target == TargetType.BRANCH:
        audience = Student.branch_id == branch_id
    elif target == TargetType.CLASS:
        audience = Student.id.in_(_placed(school_id, Enrollment.class_id == class_id))
    else:
        audience = Student.id.in_(_placed(school_id, Enrollment.section_id == section_id))
    families = await _families(db, school_id, audience)
    # A notice is per family, not per child: one alert for each login.
    per_user: dict[int, int | None] = {}
    for user_id, _student_id, branch in families:
        per_user.setdefault(user_id, branch)
    recipients = [
        (user_id, None, branch, f"notice:{notice_id}") for user_id, branch in per_user.items()
    ]
    params = {"title": title, "notice_id": notice_id}
    return await _deliver(db, event, school_id, recipients, params)


# ------------------------------------------------------------------- results


async def exam_published(
    *, school_id: int, branch_id: int, exam_id: int, exam_name: str, term_name: str
) -> None:
    """Called when an exam goes from unpublished to published."""
    await _run(
        "result",
        partial(
            _results,
            school_id=school_id,
            branch_id=branch_id,
            exam_id=exam_id,
            exam_name=exam_name,
            term_name=term_name,
        ),
    )


async def _results(
    db: AsyncSession,
    *,
    school_id: int,
    branch_id: int,
    exam_id: int,
    exam_name: str,
    term_name: str,
) -> int:
    event = AlertEvent.RESULT_PUBLISHED
    if not await _enabled(db, school_id, event):
        return 0
    with_marks = select(ExamMark.student_id).where(
        ExamMark.school_id == school_id, ExamMark.exam_id == exam_id
    )
    families = await _families(
        db, school_id, and_(Student.branch_id == branch_id, Student.id.in_(with_marks))
    )
    recipients = [(u, s, b, f"result:{exam_id}:{s}") for u, s, b in families]
    params = {"exam": exam_name, "term": term_name}
    return await _deliver(db, event, school_id, recipients, params)


# ---------------------------------------------------------------------- fees


async def payment_recorded(payment_id: int) -> None:
    await _run("fee_payment", partial(_payment, payment_id=payment_id))


async def _payment(db: AsyncSession, *, payment_id: int) -> int:
    event = AlertEvent.FEE_PAYMENT
    row = (
        await db.execute(
            select(
                Payment.school_id,
                Payment.student_id,
                Payment.receipt_no,
                Payment.amount_paise,
                Payment.status,
            ).where(Payment.id == payment_id)
        )
    ).one_or_none()
    if row is None or row.status != PaymentStatus.RECEIVED:
        return 0
    if not await _enabled(db, row.school_id, event):
        return 0
    families = await _families(db, row.school_id, Student.id == row.student_id)
    recipients = [(u, s, b, f"fee_payment:{payment_id}") for u, s, b in families]
    params = {"amount_paise": row.amount_paise, "receipt_no": row.receipt_no}
    return await _deliver(db, event, row.school_id, recipients, params)


async def send_fee_due(db: AsyncSession, school_id: int, branch_id: int | None = None) -> int:
    """Alert families about overdue unpaid invoices: at most one per invoice and family every
    seven days. Uses the caller's session; the caller commits. Returns the alerts created."""
    event = AlertEvent.FEE_DUE
    if not await _enabled(db, school_id, event):
        return 0
    paid = (
        select(
            Payment.invoice_id.label("invoice_id"),
            func.sum(Payment.amount_paise).label("paid"),
        )
        .where(Payment.status == PaymentStatus.RECEIVED)
        .group_by(Payment.invoice_id)
        .subquery()
    )
    balance = (
        Invoice.gross_paise
        - Invoice.discount_paise
        - Invoice.carried_forward_paise
        - func.coalesce(paid.c.paid, 0)
    )
    stmt = (
        select(
            Invoice.id,
            Invoice.student_id,
            Invoice.invoice_no,
            Invoice.title,
            Invoice.due_date,
            balance.label("balance"),
        )
        .select_from(Invoice)
        .join(Student, Student.id == Invoice.student_id)
        .outerjoin(paid, paid.c.invoice_id == Invoice.id)
        .where(
            Invoice.school_id == school_id,
            Invoice.status_cancelled.is_(False),
            Invoice.due_date < _today(),
            balance > 0,
            Student.status == StudentStatus.ACTIVE,
        )
    )
    if branch_id is not None:
        stmt = stmt.where(Invoice.branch_id == branch_id)
    invoices = (await db.execute(stmt)).all()
    cutoff = utcnow() - timedelta(days=FEE_DUE_REPEAT_DAYS)
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    created = 0
    for inv in invoices:
        families = await _families(db, school_id, Student.id == inv.student_id)
        if not families:
            continue
        recent = set(
            await db.scalars(
                select(NotificationLog.recipient_user_id).where(
                    NotificationLog.event_type == event,
                    NotificationLog.dedupe_key.like(f"fee_due:{inv.id}:%"),
                    NotificationLog.created_at >= cutoff,
                )
            )
        )
        recipients = [
            (u, s, b, f"fee_due:{inv.id}:{stamp}") for u, s, b in families if u not in recent
        ]
        params = {
            "invoice_no": inv.invoice_no,
            "title": inv.title,
            "balance_paise": int(inv.balance),
            "due_date": inv.due_date.isoformat(),
        }
        created += await _deliver(db, event, school_id, recipients, params)
    return created


async def run_fee_due_everywhere() -> None:
    """The hourly sweep: every active school, each in its own session."""
    async with SessionLocal() as db:
        school_ids = list(await db.scalars(select(School.id).where(School.is_active.is_(True))))
    for school_id in school_ids:
        await _run("fee_due", partial(send_fee_due, school_id=school_id))
