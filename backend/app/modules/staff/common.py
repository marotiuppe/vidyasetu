"""Shared helpers for the staff services: error builders, commit with conflict mapping, staff
lookups through the tenant scope, working days and the leave decision rule."""

from collections.abc import Iterable
from datetime import date, timedelta

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.tenant import scope_payroll, scope_staff_directory
from app.modules.attendance.models import Holiday
from app.modules.attendance.service import STAFF_ROLES, DayRules
from app.modules.users.models import Role, User

MAX_SPAN_DAYS = 366
# Staff roles a leave request of which a headmaster may decide (teachers and non-teaching staff).
HEADMASTER_DECIDES = frozenset({Role.TEACHER, Role.ACCOUNTANT, Role.CLERK})


def not_found(what: str) -> ApiError:
    return ApiError(status.HTTP_404_NOT_FOUND, f"{what} not found", "not_found")


def unprocessable(detail: str, code: str = "unprocessable") -> ApiError:
    return ApiError(422, detail, code)


def conflict(detail: str, code: str) -> ApiError:
    return ApiError(status.HTTP_409_CONFLICT, detail, code)


def forbidden(detail: str = "Not allowed", code: str = "forbidden") -> ApiError:
    return ApiError(status.HTTP_403_FORBIDDEN, detail, code)


async def commit_or_conflict(db: AsyncSession, detail: str, code: str) -> None:
    """Commit; a unique or foreign-key clash from a concurrent write becomes a 409."""
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise conflict(detail, code) from None


async def flush_or_conflict(db: AsyncSession, detail: str, code: str) -> None:
    """Flush pending rows; a unique clash becomes a 409 (the session is rolled back)."""
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise conflict(detail, code) from None


async def directory_user(db: AsyncSession, actor: User, user_id: int) -> User:
    """An active staff member inside the actor's staff directory reach (404 otherwise)."""
    user: User | None = await db.scalar(
        scope_staff_directory(select(User), actor).where(
            User.id == user_id, User.role.in_(STAFF_ROLES), User.is_active.is_(True)
        )
    )
    if user is None:
        raise not_found("Staff member")
    return user


async def payroll_user(db: AsyncSession, actor: User, user_id: int) -> User:
    """An active staff member inside the actor's payroll reach (404 otherwise)."""
    user: User | None = await db.scalar(
        scope_payroll(select(User), User, actor).where(
            User.id == user_id, User.role.in_(STAFF_ROLES), User.is_active.is_(True)
        )
    )
    if user is None:
        raise not_found("Staff member")
    return user


async def working_days(
    db: AsyncSession, school_id: int, branch_id: int | None, start: date, end: date
) -> list[date]:
    """Days in [start, end] that are working days for the branch: not Sunday and not a
    school-wide or branch holiday. Same rule as the attendance module (DayRules)."""
    holidays = list(
        await db.scalars(
            select(Holiday).where(
                Holiday.school_id == school_id,
                Holiday.date >= start,
                Holiday.date <= end,
                (Holiday.branch_id.is_(None)) | (Holiday.branch_id == branch_id),
            )
        )
    )
    out: list[date] = []
    day = start
    while day <= end:
        if (
            DayRules(day, [h for h in holidays if h.date == day]).reason(school_id, branch_id)
            is None
        ):
            out.append(day)
        day += timedelta(days=1)
    return out


def may_decide(
    actor: User,
    applicant_id: int,
    applicant_role: Role,
    applicant_branch_id: int | None,
    school_id: int | None,
) -> bool:
    """Whether `actor` may approve or reject a leave request of this applicant.

    Nobody decides their own. The school owner decides anyone in the school. Management decides
    the staff of its branch except other management. A headmaster decides only teachers,
    accountants and clerks of its branch.
    """
    if actor.school_id is None or actor.school_id != school_id or actor.id == applicant_id:
        return False
    if actor.role == Role.SCHOOL_OWNER:
        return True
    if actor.branch_id is None or applicant_branch_id != actor.branch_id:
        return False
    if actor.role == Role.MANAGEMENT:
        return applicant_role != Role.MANAGEMENT
    if actor.role == Role.HEADMASTER:
        return applicant_role in HEADMASTER_DECIDES
    return False


def round_half_up(numerator: int, denominator: int) -> int:
    """Integer division rounded half up (no floats for money)."""
    return (2 * numerator + denominator) // (2 * denominator)


def days_between(start: date, end: date) -> Iterable[date]:
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)
