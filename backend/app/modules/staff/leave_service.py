"""Leave: balances, applying, approving, rejecting and cancelling.

Counts are half days (2 = one working day). An approval writes the staff attendance of the
request's working days and keeps what it replaced, so a cancellation restores exactly what was
there before (rows the approval created are deleted).
"""

from datetime import date
from typing import Any, Literal

from sqlalchemy import Select, and_, false, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import LEAVE_DECIDER_ROLES, scope_leave_requests
from app.db.base import utcnow
from app.modules.academics.models import AcademicYear
from app.modules.attendance.models import StaffAttendance, StaffStatus
from app.modules.attendance.service import STAFF_ROLES, today
from app.modules.audit import service as audit
from app.modules.staff.common import (
    HEADMASTER_DECIDES,
    MAX_SPAN_DAYS,
    commit_or_conflict,
    conflict,
    forbidden,
    may_decide,
    not_found,
    unprocessable,
    working_days,
)
from app.modules.staff.models import LeaveRequest, LeaveStatus, LeaveType
from app.modules.staff.schemas import BalanceOut, LeaveIn, LeaveOut, LeavePage
from app.modules.users.models import Role, User

_OPEN = (LeaveStatus.PENDING, LeaveStatus.APPROVED)


async def _year_window(db: AsyncSession, school_id: int, day: date) -> tuple[date, date]:
    """The current academic year. Without one set, the April to March year containing `day`."""
    year = await db.scalar(
        select(AcademicYear)
        .where(AcademicYear.school_id == school_id, AcademicYear.is_current.is_(True))
        .limit(1)
    )
    if year is not None:
        return year.start_date, year.end_date
    start_year = day.year if day.month >= 4 else day.year - 1
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


async def _used_half_days(
    db: AsyncSession, user_id: int, leave_type_id: int, start: date, end: date
) -> int:
    """Approved half days of one leave type, counted by the request's first day."""
    total = await db.scalar(
        select(func.coalesce(func.sum(LeaveRequest.half_days), 0)).where(
            LeaveRequest.user_id == user_id,
            LeaveRequest.leave_type_id == leave_type_id,
            LeaveRequest.status == LeaveStatus.APPROVED,
            LeaveRequest.from_date >= start,
            LeaveRequest.from_date <= end,
        )
    )
    return int(total or 0)


async def balances(db: AsyncSession, actor: User) -> list[BalanceOut]:
    if actor.school_id is None:
        return []
    start, end = await _year_window(db, actor.school_id, today())
    types = await db.scalars(
        select(LeaveType)
        .where(LeaveType.school_id == actor.school_id, LeaveType.is_active.is_(True))
        .order_by(LeaveType.name, LeaveType.id)
    )
    out: list[BalanceOut] = []
    for leave_type in types:
        total = leave_type.days_per_year * 2
        used = await _used_half_days(db, actor.id, leave_type.id, start, end)
        out.append(
            BalanceOut(
                leave_type_id=leave_type.id,
                name=leave_type.name,
                is_paid=leave_type.is_paid,
                total_half_days=total,
                used_half_days=used,
                remaining_half_days=max(0, total - used),
            )
        )
    return out


# ---- queries ----


def _leave_query(*cols: Any) -> Select[Any]:
    return (
        select(*cols)
        .select_from(LeaveRequest)
        .join(User, User.id == LeaveRequest.user_id)
        .join(LeaveType, LeaveType.id == LeaveRequest.leave_type_id)
    )


def _approvals_clause(actor: User) -> Any:
    """Requests the actor may decide (the decision rule in SQL form)."""
    if actor.role == Role.SCHOOL_OWNER:
        return LeaveRequest.user_id != actor.id
    if actor.branch_id is None:
        return false()
    same_branch = and_(LeaveRequest.branch_id == actor.branch_id, LeaveRequest.user_id != actor.id)
    if actor.role == Role.MANAGEMENT:
        return and_(same_branch, User.role != Role.MANAGEMENT)
    return and_(same_branch, User.role.in_(HEADMASTER_DECIDES))


def _filtered(cols: tuple[Any, ...], actor: User, scope: str, status: LeaveStatus | None) -> Any:
    clause = _approvals_clause(actor) if scope == "approvals" else LeaveRequest.user_id == actor.id
    stmt = scope_leave_requests(_leave_query(*cols), actor).where(clause)
    if status is not None:
        stmt = stmt.where(LeaveRequest.status == status)
    return stmt


def _may_cancel(
    actor: User, req: LeaveRequest, role: Role, branch_id: int | None, day: date
) -> bool:
    if req.status == LeaveStatus.PENDING:
        return req.user_id == actor.id
    if req.status == LeaveStatus.APPROVED:
        if req.user_id == actor.id:
            return day < req.from_date
        return may_decide(actor, req.user_id, role, branch_id, req.school_id)
    return False


def _out(actor: User, row: Any) -> LeaveOut:
    req, full_name, role, branch_id, type_name = row
    decidable = req.status == LeaveStatus.PENDING and may_decide(
        actor, req.user_id, role, branch_id, req.school_id
    )
    return LeaveOut(
        id=req.id,
        user_id=req.user_id,
        full_name=full_name,
        leave_type_id=req.leave_type_id,
        leave_type_name=type_name,
        from_date=req.from_date,
        to_date=req.to_date,
        half_day=req.half_day,
        half_days=req.half_days,
        reason=req.reason,
        status=req.status.value,
        decision_note=req.decision_note,
        can_decide=decidable,
        can_cancel=_may_cancel(actor, req, role, branch_id, today()),
    )


_ROW_COLS: tuple[Any, ...] = (
    LeaveRequest,
    User.full_name,
    User.role,
    User.branch_id,
    LeaveType.name,
)


async def _load(db: AsyncSession, actor: User, leave_id: int) -> Any:
    """A request inside the actor's reach (404 otherwise), as a row of `_ROW_COLS`."""
    row = (
        await db.execute(
            scope_leave_requests(_leave_query(*_ROW_COLS), actor).where(LeaveRequest.id == leave_id)
        )
    ).first()
    if row is None:
        raise not_found("Leave request")
    return row


async def list_leave(
    db: AsyncSession,
    actor: User,
    *,
    scope: Literal["mine", "approvals"],
    status: LeaveStatus | None,
    page: int,
    page_size: int,
) -> LeavePage:
    if scope == "approvals" and actor.role not in LEAVE_DECIDER_ROLES:
        raise forbidden()
    total = await db.scalar(_filtered((func.count(LeaveRequest.id),), actor, scope, status))
    stmt = (
        _filtered(_ROW_COLS, actor, scope, status)
        .order_by(LeaveRequest.from_date.desc(), LeaveRequest.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).all()
    return LeavePage(
        items=[_out(actor, r) for r in rows],
        total=int(total or 0),
        page=page,
        page_size=page_size,
    )


# ---- applying ----


async def apply_leave(db: AsyncSession, actor: User, data: LeaveIn) -> LeaveOut:
    if actor.role not in STAFF_ROLES or actor.school_id is None:
        raise forbidden("Only staff can apply for leave")
    if actor.branch_id is None:
        raise unprocessable("Your account has no branch", "no_branch")
    leave_type = await db.scalar(
        select(LeaveType).where(
            LeaveType.id == data.leave_type_id, LeaveType.school_id == actor.school_id
        )
    )
    if leave_type is None:
        raise not_found("Leave type")
    if not leave_type.is_active:
        raise unprocessable("This leave type is switched off", "leave_type_inactive")
    if (data.to_date - data.from_date).days + 1 > MAX_SPAN_DAYS:
        raise unprocessable(f"A leave request is limited to {MAX_SPAN_DAYS} days", "span_too_long")
    days = await working_days(db, actor.school_id, actor.branch_id, data.from_date, data.to_date)
    if not days:
        raise unprocessable("No working day in the requested dates", "no_working_day")
    half_days = 1 if data.half_day else 2 * len(days)

    overlap = await db.scalar(
        select(func.count(LeaveRequest.id)).where(
            LeaveRequest.user_id == actor.id,
            LeaveRequest.status.in_(_OPEN),
            LeaveRequest.from_date <= data.to_date,
            LeaveRequest.to_date >= data.from_date,
        )
    )
    if overlap:
        raise conflict("You already have a leave request for these dates", "leave_overlap")
    if leave_type.is_paid:
        start, end = await _year_window(db, actor.school_id, today())
        used = await _used_half_days(db, actor.id, leave_type.id, start, end)
        if used + half_days > leave_type.days_per_year * 2:
            raise conflict(
                "This leave is more than your remaining balance", "leave_balance_exceeded"
            )

    req = LeaveRequest(
        school_id=actor.school_id,
        branch_id=actor.branch_id,
        user_id=actor.id,
        leave_type_id=leave_type.id,
        from_date=data.from_date,
        to_date=data.to_date,
        half_day=data.half_day,
        half_days=half_days,
        reason=data.reason,
        status=LeaveStatus.PENDING,
    )
    db.add(req)
    await commit_or_conflict(
        db, "The leave request could not be saved; try again", "leave_conflict"
    )
    return _out(actor, await _load(db, actor, req.id))


# ---- deciding and cancelling ----


async def _write_attendance(
    db: AsyncSession, actor: User, req: LeaveRequest, days: list[date]
) -> list[dict[str, Any]]:
    """Upsert the attendance of the working days; return what was there before, for a restore."""
    status = StaffStatus.HALF_DAY if req.half_day else StaffStatus.LEAVE
    existing: dict[date, StaffAttendance] = {}
    if days:
        rows = await db.scalars(
            select(StaffAttendance).where(
                StaffAttendance.user_id == req.user_id, StaffAttendance.date.in_(days)
            )
        )
        existing = {r.date: r for r in rows}
    snapshot: list[dict[str, Any]] = []
    for day in days:
        rec = existing.get(day)
        if rec is None:
            db.add(
                StaffAttendance(
                    school_id=req.school_id,
                    branch_id=req.branch_id,
                    user_id=req.user_id,
                    date=day,
                    status=status,
                    remark=None,
                    marked_by=actor.id,
                )
            )
            snapshot.append({"date": day.isoformat(), "previous": None, "previous_remark": None})
        else:
            snapshot.append(
                {
                    "date": day.isoformat(),
                    "previous": rec.status.value,
                    "previous_remark": rec.remark,
                }
            )
            rec.status = status
            rec.marked_by = actor.id
    return snapshot


async def decide(
    db: AsyncSession, actor: User, leave_id: int, *, approve: bool, note: str | None
) -> LeaveOut:
    req, _name, role, branch_id, _type = await _load(db, actor, leave_id)
    if not may_decide(actor, req.user_id, role, branch_id, req.school_id):
        raise forbidden()
    if req.status != LeaveStatus.PENDING:
        raise conflict("Only a pending request can be decided", "leave_not_pending")
    if approve:
        leave_type = await db.get(LeaveType, req.leave_type_id)
        if leave_type is None:
            raise not_found("Leave type")
        if leave_type.is_paid:
            start, end = await _year_window(db, req.school_id, today())
            used = await _used_half_days(db, req.user_id, leave_type.id, start, end)
            if used + req.half_days > leave_type.days_per_year * 2:
                raise conflict(
                    "Approving this leave would exceed the balance", "leave_balance_exceeded"
                )
        days = await working_days(db, req.school_id, req.branch_id, req.from_date, req.to_date)
        req.attendance_snapshot = await _write_attendance(db, actor, req, days)
        req.status = LeaveStatus.APPROVED
    else:
        req.status = LeaveStatus.REJECTED
    req.decided_by = actor.id
    req.decided_at = utcnow()
    req.decision_note = note
    await audit.record(
        db,
        actor,
        "leave.approved" if approve else "leave.rejected",
        "leave_request",
        req.id,
        detail={"half_days": req.half_days},
        school_id=req.school_id,
        branch_id=req.branch_id,
    )
    await commit_or_conflict(
        db, "Attendance was changed by someone else; reload and retry", "attendance_conflict"
    )
    return _out(actor, await _load(db, actor, leave_id))


async def _restore_attendance(db: AsyncSession, req: LeaveRequest) -> None:
    entries = req.attendance_snapshot or []
    if not entries:
        return
    days = [date.fromisoformat(e["date"]) for e in entries]
    rows = await db.scalars(
        select(StaffAttendance).where(
            StaffAttendance.user_id == req.user_id, StaffAttendance.date.in_(days)
        )
    )
    by_day = {r.date: r for r in rows}
    for entry in entries:
        rec = by_day.get(date.fromisoformat(entry["date"]))
        if rec is None:
            continue
        if entry["previous"] is None:
            await db.delete(rec)
        else:
            rec.status = StaffStatus(entry["previous"])
            rec.remark = entry["previous_remark"]
    req.attendance_snapshot = None


async def cancel(db: AsyncSession, actor: User, leave_id: int) -> LeaveOut:
    req, _name, role, branch_id, _type = await _load(db, actor, leave_id)
    if req.status not in _OPEN:
        raise conflict("This request cannot be cancelled", "leave_not_cancellable")
    if not _may_cancel(actor, req, role, branch_id, today()):
        if req.status == LeaveStatus.APPROVED and req.user_id == actor.id:
            raise conflict(
                "Leave that has started can only be cancelled by an approver", "leave_started"
            )
        raise forbidden()
    was_approved = req.status == LeaveStatus.APPROVED
    if was_approved:
        await _restore_attendance(db, req)
    req.status = LeaveStatus.CANCELLED
    if was_approved:
        await audit.record(
            db,
            actor,
            "leave.cancelled",
            "leave_request",
            req.id,
            detail={"half_days": req.half_days},
            school_id=req.school_id,
            branch_id=req.branch_id,
        )
    await commit_or_conflict(
        db, "Attendance was changed by someone else; reload and retry", "attendance_conflict"
    )
    return _out(actor, await _load(db, actor, leave_id))
