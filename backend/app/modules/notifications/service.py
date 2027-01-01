"""In-app alerts: the signed-in user's inbox, and the Automation page for school staff."""

from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement

from app.core.errors import ApiError
from app.core.tenant import (
    AUTOMATION_EDIT_ROLES,
    AUTOMATION_ROLES,
    AnySelect,
    scope_alerts,
    scope_automation_log,
    scope_students,
)
from app.db.base import utcnow
from app.modules.notifications import events
from app.modules.notifications.models import AlertEvent, AlertStatus, NotificationLog
from app.modules.notifications.schemas import (
    AlertOut,
    AlertPage,
    AutomationOut,
    FeeRunOut,
    LogItemOut,
    LogPage,
    RuleOut,
)
from app.modules.settings import service as settings_service
from app.modules.settings.service import Ctx
from app.modules.students.models import Student
from app.modules.users.models import Role, User

RULE_SETTINGS: dict[AlertEvent, str] = {event: rule.setting for event, rule in events.RULES.items()}


def _not_found() -> ApiError:
    return ApiError(404, "Alert not found", "not_found")


def _forbidden() -> ApiError:
    return ApiError(403, "Not allowed", "forbidden")


def _school_of(user: User, *, edit: bool = False) -> int:
    """The user's school id, or 403 when the role may not use the Automation page."""
    roles = AUTOMATION_EDIT_ROLES if edit else AUTOMATION_ROLES
    if user.role not in roles or user.school_id is None:
        raise _forbidden()
    return user.school_id


async def _visible(db: AsyncSession, user: User) -> list[ColumnElement[bool]]:
    """What the user may still read, checked now and not only when the alert was made: the alert
    is not cancelled, its student is still theirs, and the school still shows that kind of data
    to families."""
    own = scope_students(select(Student.id), user)
    conditions: list[ColumnElement[bool]] = [
        NotificationLog.status == AlertStatus.SENT,
        or_(NotificationLog.student_id.is_(None), NotificationLog.student_id.in_(own)),
    ]
    if user.role in (Role.PARENT, Role.STUDENT) and user.school_id is not None:
        hidden = [
            event
            for event, rule in events.RULES.items()
            if rule.portal is not None
            and not await settings_service.get_bool(db, rule.portal, school_id=user.school_id)
        ]
        if hidden:
            conditions.append(NotificationLog.event_type.not_in(hidden))
    return conditions


def _inbox(stmt: AnySelect, user: User, visible: list[ColumnElement[bool]]) -> AnySelect:
    return scope_alerts(stmt, user).where(*visible)


# ------------------------------------------------------------------ inbox


async def list_alerts(
    db: AsyncSession, user: User, *, unread_only: bool, page: int, page_size: int
) -> AlertPage:
    visible = await _visible(db, user)
    stmt = _inbox(
        select(NotificationLog, Student.first_name, Student.last_name).outerjoin(
            Student, Student.id == NotificationLog.student_id
        ),
        user,
        visible,
    )
    count = _inbox(select(func.count(NotificationLog.id)), user, visible)
    if unread_only:
        stmt = stmt.where(NotificationLog.read_at.is_(None))
        count = count.where(NotificationLog.read_at.is_(None))
    total = await db.scalar(count) or 0
    unread = await unread_count(db, user)
    rows = await db.execute(
        stmt.order_by(NotificationLog.created_at.desc(), NotificationLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        AlertOut(
            id=log.id,
            event_type=log.event_type,
            params=log.params or {},
            student_id=log.student_id,
            student_name=f"{first} {last}" if first is not None and last is not None else None,
            created_at=log.created_at,
            read_at=log.read_at,
        )
        for log, first, last in rows.all()
    ]
    return AlertPage(items=items, total=total, page=page, page_size=page_size, unread=unread)


async def unread_count(db: AsyncSession, user: User) -> int:
    visible = await _visible(db, user)
    stmt = _inbox(select(func.count(NotificationLog.id)), user, visible).where(
        NotificationLog.read_at.is_(None)
    )
    return int(await db.scalar(stmt) or 0)


async def mark_read(db: AsyncSession, user: User, alert_id: int) -> None:
    visible = await _visible(db, user)
    stmt = _inbox(select(NotificationLog), user, visible).where(NotificationLog.id == alert_id)
    log = await db.scalar(stmt)
    if log is None:
        raise _not_found()
    if log.read_at is None:
        log.read_at = utcnow()
        await db.commit()


async def mark_all_read(db: AsyncSession, user: User) -> None:
    await db.execute(
        update(NotificationLog)
        .where(
            NotificationLog.school_id == user.school_id,
            NotificationLog.recipient_user_id == user.id,
            NotificationLog.read_at.is_(None),
            *await _visible(db, user),
        )
        .values(read_at=utcnow())
    )
    await db.commit()


# ---------------------------------------- data export (see app/modules/datarights/export.py)


def _export_row(log: NotificationLog) -> dict[str, Any]:
    return {
        "event": log.event_type.value,
        "channel": log.channel,
        "details": log.params or {},
        "created_at": log.created_at,
        "read_at": log.read_at,
    }


async def export_own(db: AsyncSession, user: User) -> list[dict[str, Any]]:
    """The user's own alerts, limited to the ones they may still read in the app."""
    stmt = _inbox(select(NotificationLog), user, await _visible(db, user))
    rows = await db.scalars(stmt.order_by(NotificationLog.id))
    return [{**_export_row(log), "student_id": log.student_id} for log in rows]


async def export_student(
    db: AsyncSession, actor: User, student_id: int, school_id: int
) -> list[dict[str, Any]]:
    """Alerts about one student, for a student record export. The caller has already checked that
    the student is in the actor's scope. A parent gets only their own alerts, since another
    guardian's alerts and read times are not theirs; staff get every recipient, cancelled too."""
    about = (NotificationLog.student_id == student_id, NotificationLog.school_id == school_id)
    if actor.role == Role.PARENT:
        stmt = _inbox(select(NotificationLog), actor, await _visible(db, actor)).where(*about)
        rows = await db.scalars(stmt.order_by(NotificationLog.id))
        return [_export_row(log) for log in rows]
    result = await db.execute(
        select(NotificationLog, User.full_name)
        .join(User, User.id == NotificationLog.recipient_user_id)
        .where(*about)
        .order_by(NotificationLog.id)
    )
    return [
        {**_export_row(log), "recipient": name, "status": log.status.value} for log, name in result
    ]


# ------------------------------------------------------------- automation


async def automation_rules(db: AsyncSession, user: User) -> AutomationOut:
    school_id = _school_of(user)
    keys = [RULE_SETTINGS[event] for event in AlertEvent]
    values = await settings_service.resolve_many(db, keys, Ctx(school_id=school_id))
    return AutomationOut(
        rules=[
            RuleOut(key=event, enabled=bool(values[RULE_SETTINGS[event]])) for event in AlertEvent
        ],
        can_edit=user.role in AUTOMATION_EDIT_ROLES,
    )


async def set_rule(db: AsyncSession, user: User, event: AlertEvent, enabled: bool) -> AutomationOut:
    _school_of(user, edit=True)
    await settings_service.put_value(
        db, user, "school", RULE_SETTINGS[event], enabled, user.school_id, None
    )
    return await automation_rules(db, user)


async def delivery_log(
    db: AsyncSession,
    user: User,
    *,
    event_type: AlertEvent | None,
    page: int,
    page_size: int,
) -> LogPage:
    _school_of(user)
    recipient = aliased(User)
    stmt = scope_automation_log(
        select(
            NotificationLog,
            recipient.full_name,
            Student.first_name,
            Student.last_name,
        )
        .join(recipient, recipient.id == NotificationLog.recipient_user_id)
        .outerjoin(Student, Student.id == NotificationLog.student_id),
        user,
    )
    count = scope_automation_log(select(func.count(NotificationLog.id)), user)
    if event_type is not None:
        stmt = stmt.where(NotificationLog.event_type == event_type)
        count = count.where(NotificationLog.event_type == event_type)
    total = await db.scalar(count) or 0
    rows = await db.execute(
        stmt.order_by(NotificationLog.created_at.desc(), NotificationLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        LogItemOut(
            id=log.id,
            event_type=log.event_type,
            recipient_name=recipient_name,
            student_name=f"{first} {last}" if first is not None and last is not None else None,
            created_at=log.created_at,
            read_at=log.read_at,
            status=log.status.value,
        )
        for log, recipient_name, first, last in rows.all()
    ]
    return LogPage(items=items, total=total, page=page, page_size=page_size)


async def run_fee_reminders(db: AsyncSession, user: User) -> FeeRunOut:
    """Send the overdue-fee alerts now. Management sends them for their branch only."""
    school_id = _school_of(user, edit=True)
    branch_id = None if user.role == Role.SCHOOL_OWNER else user.branch_id
    if user.role != Role.SCHOOL_OWNER and branch_id is None:
        raise _forbidden()
    created = await events.send_fee_due(db, school_id, branch_id)
    await db.commit()
    return FeeRunOut(created=created)
