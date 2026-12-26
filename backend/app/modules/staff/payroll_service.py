"""Salary lines, payroll runs and payslips.

A run pays every active staff member of the branch who has salary lines. Unpaid half days in the
month are: 2 per `absent` row, 1 per `half_day` row not covered by approved paid leave, and the
days of approved unpaid leave (2 per day, 1 for a half day). A day is counted once: an unpaid leave
day is counted by the leave rule even if its attendance row says absent or half day.
Loss of pay = gross x unpaid half days / (2 x calendar days in the month), rounded half up.
"""

import calendar
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import PAYROLL_ROLES, scope_branches, scope_payroll
from app.db.base import utcnow
from app.modules.attendance.models import StaffAttendance, StaffStatus
from app.modules.attendance.service import STAFF_ROLES, today
from app.modules.audit import service as audit
from app.modules.branches.models import Branch
from app.modules.schools.models import School, SchoolLogo
from app.modules.staff.common import (
    commit_or_conflict,
    conflict,
    days_between,
    flush_or_conflict,
    forbidden,
    not_found,
    payroll_user,
    round_half_up,
    unprocessable,
    working_days,
)
from app.modules.staff.models import (
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    PayrollRun,
    PayrollStatus,
    Payslip,
    SalaryKind,
    SalaryLine,
    StaffProfile,
)
from app.modules.staff.schemas import (
    PaidIn,
    PayslipOut,
    RunCreate,
    RunDetail,
    RunOut,
    SalaryIn,
    SalaryLineOut,
    SalaryOut,
)
from app.modules.users.models import User


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    last = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last)


def _lines_out(lines: Iterable[SalaryLine]) -> list[SalaryLineOut]:
    return [
        SalaryLineOut(name=ln.name, kind=ln.kind.value, amount_paise=ln.amount_paise)
        for ln in lines
    ]


def _salary_out(lines: list[SalaryLine]) -> SalaryOut:
    gross = sum(ln.amount_paise for ln in lines if ln.kind == SalaryKind.EARNING)
    deductions = sum(ln.amount_paise for ln in lines if ln.kind == SalaryKind.DEDUCTION)
    return SalaryOut(lines=_lines_out(lines), gross_paise=gross, deductions_paise=deductions)


# ---- salary lines ----


async def get_salary(db: AsyncSession, actor: User, user_id: int) -> SalaryOut:
    """Own salary lines (any staff member) or another staff member's in the payroll reach."""
    if user_id == actor.id and actor.role in STAFF_ROLES and actor.school_id is not None:
        target_id, school_id = actor.id, actor.school_id
    else:
        if actor.role not in PAYROLL_ROLES:
            raise forbidden()
        target = await payroll_user(db, actor, user_id)
        if target.school_id is None:
            raise not_found("Staff member")
        target_id, school_id = target.id, target.school_id
    rows = await db.scalars(
        select(SalaryLine)
        .where(SalaryLine.school_id == school_id, SalaryLine.user_id == target_id)
        .order_by(SalaryLine.id)
    )
    return _salary_out(list(rows))


async def replace_salary(db: AsyncSession, actor: User, user_id: int, data: SalaryIn) -> SalaryOut:
    if user_id == actor.id:
        raise forbidden("You cannot change your own salary", "own_salary")
    target = await payroll_user(db, actor, user_id)
    if target.branch_id is None or target.school_id is None:
        raise unprocessable("This staff member has no branch", "no_branch")
    await db.execute(
        delete(SalaryLine).where(
            SalaryLine.school_id == target.school_id, SalaryLine.user_id == target.id
        )
    )
    lines = [
        SalaryLine(
            school_id=target.school_id,
            branch_id=target.branch_id,
            user_id=target.id,
            name=ln.name,
            kind=ln.kind,
            amount_paise=ln.amount_paise,
        )
        for ln in data.lines
    ]
    db.add_all(lines)
    await audit.record(
        db,
        actor,
        "salary.updated",
        "salary",
        target.id,
        detail={"lines": len(lines)},
        school_id=target.school_id,
        branch_id=target.branch_id,
    )
    await commit_or_conflict(
        db, "Salary was changed by someone else; reload and retry", "salary_conflict"
    )
    return _salary_out(lines)


# ---- runs ----


async def _branch_for_run(db: AsyncSession, actor: User, branch_id: int | None) -> Branch:
    """The branch a run is for. Branch-level payroll staff use their own; the owner names one."""
    if actor.branch_id is not None:
        if branch_id is not None and branch_id != actor.branch_id:
            raise not_found("Branch")
        wanted = actor.branch_id
    else:
        if branch_id is None:
            raise unprocessable("branch_id is required", "branch_required")
        wanted = branch_id
    branch: Branch | None = await db.scalar(
        scope_branches(select(Branch), actor).where(Branch.id == wanted)
    )
    if branch is None:
        raise not_found("Branch")
    return branch


async def _run_scoped(db: AsyncSession, actor: User, run_id: int) -> PayrollRun:
    run: PayrollRun | None = await db.scalar(
        scope_payroll(select(PayrollRun), PayrollRun, actor).where(PayrollRun.id == run_id)
    )
    if run is None:
        raise not_found("Payroll run")
    return run


def _slip_status(run: PayrollRun, slip: Payslip) -> str:
    return "paid" if slip.paid_on is not None else run.status.value


def _slip_out(run: PayrollRun, slip: Payslip, full_name: str) -> PayslipOut:
    return PayslipOut(
        id=slip.id,
        run_id=run.id,
        user_id=slip.user_id,
        full_name=full_name,
        year=run.year,
        month=run.month,
        status=_slip_status(run, slip),
        gross_paise=slip.gross_paise,
        deductions_paise=slip.deductions_paise,
        unpaid_half_days=slip.unpaid_half_days,
        loss_of_pay_paise=slip.loss_of_pay_paise,
        net_paise=slip.net_paise,
        lines=[SalaryLineOut(**ln) for ln in slip.lines],
        paid_on=slip.paid_on,
        payment_mode=slip.payment_mode.value if slip.payment_mode else None,
    )


def _run_out(run: PayrollRun, branch_name: str, staff: int, net: int) -> RunOut:
    return RunOut(
        id=run.id,
        branch_id=run.branch_id,
        branch_name=branch_name,
        year=run.year,
        month=run.month,
        status=run.status.value,
        staff_count=staff,
        net_total_paise=net,
    )


async def _detail(db: AsyncSession, run: PayrollRun) -> RunDetail:
    branch_name = await db.scalar(select(Branch.name).where(Branch.id == run.branch_id)) or ""
    rows = (
        await db.execute(
            select(Payslip, User.full_name)
            .join(User, User.id == Payslip.user_id)
            .where(Payslip.run_id == run.id)
            .order_by(User.full_name, User.id)
        )
    ).all()
    slips = [_slip_out(run, slip, name) for slip, name in rows]
    net_total = sum(slip.net_paise for slip, _ in rows)
    base = _run_out(run, branch_name, len(rows), net_total)
    return RunDetail(**base.model_dump(), payslips=slips)


def _leave_coverage(
    leaves: list[tuple[LeaveRequest, bool]], working: set[date], first: date, last: date
) -> tuple[set[date], dict[date, int]]:
    """Working days covered by approved paid leave, and half-day units per day of unpaid leave."""
    paid_days: set[date] = set()
    unpaid_units: dict[date, int] = {}
    for req, is_paid in leaves:
        for day in days_between(max(req.from_date, first), min(req.to_date, last)):
            if day not in working:
                continue
            if is_paid:
                paid_days.add(day)
            else:
                unpaid_units[day] = 1 if req.half_day else 2
    return paid_days, unpaid_units


async def _build_payslips(db: AsyncSession, run: PayrollRun) -> None:
    """Replace the run's payslips with ones computed from the current data."""
    await db.execute(delete(Payslip).where(Payslip.run_id == run.id))
    staff = list(
        await db.scalars(
            select(User).where(
                User.school_id == run.school_id,
                User.branch_id == run.branch_id,
                User.role.in_(STAFF_ROLES),
                User.is_active.is_(True),
            )
        )
    )
    ids = [u.id for u in staff]
    if not ids:
        return
    lines: dict[int, list[SalaryLine]] = defaultdict(list)
    for line in await db.scalars(
        select(SalaryLine)
        .where(SalaryLine.school_id == run.school_id, SalaryLine.user_id.in_(ids))
        .order_by(SalaryLine.id)
    ):
        lines[line.user_id].append(line)

    first, last = _month_bounds(run.year, run.month)
    working = set(await working_days(db, run.school_id, run.branch_id, first, last))
    records: dict[int, list[StaffAttendance]] = defaultdict(list)
    for rec in await db.scalars(
        select(StaffAttendance).where(
            StaffAttendance.school_id == run.school_id,
            StaffAttendance.user_id.in_(ids),
            StaffAttendance.date >= first,
            StaffAttendance.date <= last,
        )
    ):
        records[rec.user_id].append(rec)
    leaves: dict[int, list[tuple[LeaveRequest, bool]]] = defaultdict(list)
    leave_rows = await db.execute(
        select(LeaveRequest, LeaveType.is_paid)
        .join(LeaveType, LeaveType.id == LeaveRequest.leave_type_id)
        .where(
            LeaveRequest.school_id == run.school_id,
            LeaveRequest.user_id.in_(ids),
            LeaveRequest.status == LeaveStatus.APPROVED,
            LeaveRequest.from_date <= last,
            LeaveRequest.to_date >= first,
        )
    )
    for req, is_paid in leave_rows.all():
        leaves[req.user_id].append((req, is_paid))

    days_in_month = calendar.monthrange(run.year, run.month)[1]
    for user in staff:
        user_lines = lines.get(user.id)
        if not user_lines:
            continue
        paid_days, unpaid_units = _leave_coverage(leaves.get(user.id, []), working, first, last)
        unpaid = sum(unpaid_units.values())
        for rec in records.get(user.id, []):
            if rec.date in unpaid_units:
                continue  # counted by the unpaid leave rule
            if rec.status == StaffStatus.ABSENT:
                unpaid += 2
            elif rec.status == StaffStatus.HALF_DAY and rec.date not in paid_days:
                unpaid += 1
        gross = sum(ln.amount_paise for ln in user_lines if ln.kind == SalaryKind.EARNING)
        deductions = sum(ln.amount_paise for ln in user_lines if ln.kind == SalaryKind.DEDUCTION)
        loss = round_half_up(gross * unpaid, 2 * days_in_month)
        db.add(
            Payslip(
                school_id=run.school_id,
                branch_id=run.branch_id,
                run_id=run.id,
                user_id=user.id,
                gross_paise=gross,
                deductions_paise=deductions,
                unpaid_half_days=unpaid,
                loss_of_pay_paise=loss,
                net_paise=max(0, gross - deductions - loss),
                lines=[
                    {"name": ln.name, "kind": ln.kind.value, "amount_paise": ln.amount_paise}
                    for ln in user_lines
                ],
            )
        )


async def list_runs(db: AsyncSession, actor: User) -> list[RunOut]:
    stats = (
        select(
            Payslip.run_id.label("run_id"),
            func.count(Payslip.id).label("staff"),
            func.coalesce(func.sum(Payslip.net_paise), 0).label("net"),
        )
        .group_by(Payslip.run_id)
        .subquery()
    )
    stmt = scope_payroll(
        select(PayrollRun, Branch.name, stats.c.staff, stats.c.net)
        .join(Branch, Branch.id == PayrollRun.branch_id)
        .outerjoin(stats, stats.c.run_id == PayrollRun.id),
        PayrollRun,
        actor,
    ).order_by(PayrollRun.year.desc(), PayrollRun.month.desc(), PayrollRun.id.desc())
    rows = (await db.execute(stmt)).all()
    return [_run_out(run, name, int(staff or 0), int(net or 0)) for run, name, staff, net in rows]


async def get_run(db: AsyncSession, actor: User, run_id: int) -> RunDetail:
    return await _detail(db, await _run_scoped(db, actor, run_id))


async def create_run(db: AsyncSession, actor: User, data: RunCreate) -> RunDetail:
    today_ = today()
    if (data.year, data.month) > (today_.year, today_.month):
        raise unprocessable("Payroll cannot be run for a future month", "future_month")
    branch = await _branch_for_run(db, actor, data.branch_id)
    existing = await db.scalar(
        select(PayrollRun.id).where(
            PayrollRun.branch_id == branch.id,
            PayrollRun.year == data.year,
            PayrollRun.month == data.month,
        )
    )
    if existing is not None:
        raise conflict("A payroll run already exists for this month", "run_exists")
    run = PayrollRun(
        school_id=branch.school_id,
        branch_id=branch.id,
        year=data.year,
        month=data.month,
        status=PayrollStatus.DRAFT,
        created_by=actor.id,
    )
    db.add(run)
    await flush_or_conflict(db, "A payroll run already exists for this month", "run_exists")
    await _build_payslips(db, run)
    await commit_or_conflict(db, "A payroll run already exists for this month", "run_exists")
    await db.refresh(run)
    return await _detail(db, run)


async def regenerate_run(db: AsyncSession, actor: User, run_id: int) -> RunDetail:
    run = await _run_scoped(db, actor, run_id)
    if run.status != PayrollStatus.DRAFT:
        raise conflict("A finalised payroll run cannot be changed", "run_finalised")
    await _build_payslips(db, run)
    await commit_or_conflict(
        db, "The payroll run could not be regenerated; try again", "run_conflict"
    )
    return await _detail(db, run)


async def finalise_run(db: AsyncSession, actor: User, run_id: int) -> RunDetail:
    run = await _run_scoped(db, actor, run_id)
    if run.status != PayrollStatus.DRAFT:
        raise conflict("This payroll run is already finalised", "run_finalised")
    run.status = PayrollStatus.FINALISED
    run.finalised_at = utcnow()
    count = await db.scalar(select(func.count(Payslip.id)).where(Payslip.run_id == run.id))
    await audit.record(
        db,
        actor,
        "payroll.finalised",
        "payroll_run",
        run.id,
        detail={"year": run.year, "month": run.month, "staff_count": int(count or 0)},
        school_id=run.school_id,
        branch_id=run.branch_id,
    )
    await commit_or_conflict(
        db, "The payroll run could not be finalised; try again", "run_conflict"
    )
    return await _detail(db, run)


async def delete_run(db: AsyncSession, actor: User, run_id: int) -> None:
    run = await _run_scoped(db, actor, run_id)
    if run.status != PayrollStatus.DRAFT:
        raise conflict("A finalised payroll run cannot be deleted", "run_finalised")
    await db.execute(delete(Payslip).where(Payslip.run_id == run.id))
    await db.delete(run)
    await commit_or_conflict(db, "The payroll run could not be deleted; try again", "run_conflict")


# ---- payslips ----


async def mark_paid(db: AsyncSession, actor: User, payslip_id: int, data: PaidIn) -> PayslipOut:
    row = (
        await db.execute(
            scope_payroll(
                select(Payslip, PayrollRun, User.full_name)
                .join(PayrollRun, PayrollRun.id == Payslip.run_id)
                .join(User, User.id == Payslip.user_id)
                .where(Payslip.id == payslip_id),
                Payslip,
                actor,
            )
        )
    ).first()
    if row is None:
        raise not_found("Payslip")
    slip, run, full_name = row
    if run.status != PayrollStatus.FINALISED:
        raise conflict("Mark a payslip paid only after its run is finalised", "run_not_finalised")
    if slip.paid_on is not None:
        raise conflict("This payslip is already marked paid", "already_paid")
    slip.paid_on = data.paid_on
    slip.payment_mode = data.payment_mode
    await audit.record(
        db,
        actor,
        "payslip.paid",
        "payslip",
        slip.id,
        detail={"payment_mode": data.payment_mode.value},
        school_id=slip.school_id,
        branch_id=slip.branch_id,
    )
    await commit_or_conflict(db, "The payslip could not be saved; try again", "payslip_conflict")
    return _slip_out(run, slip, full_name)


async def own_payslips(db: AsyncSession, actor: User) -> list[PayslipOut]:
    rows = (
        await db.execute(
            select(Payslip, PayrollRun, User.full_name)
            .join(PayrollRun, PayrollRun.id == Payslip.run_id)
            .join(User, User.id == Payslip.user_id)
            .where(
                Payslip.user_id == actor.id,
                Payslip.school_id == actor.school_id,
                PayrollRun.status == PayrollStatus.FINALISED,
            )
            .order_by(PayrollRun.year.desc(), PayrollRun.month.desc(), Payslip.id.desc())
        )
    ).all()
    return [_slip_out(run, slip, name) for slip, run, name in rows]


async def payslip_pdf_data(db: AsyncSession, actor: User, payslip_id: int) -> dict[str, Any]:
    """Everything the payslip PDF shows. Payroll staff in reach, or the employee for their own
    finalised payslip."""
    stmt = (
        select(
            Payslip,
            PayrollRun,
            User.full_name,
            Branch.name,
            StaffProfile.designation,
            StaffProfile.employee_code,
            School.name,
        )
        .join(PayrollRun, PayrollRun.id == Payslip.run_id)
        .join(User, User.id == Payslip.user_id)
        .join(Branch, Branch.id == Payslip.branch_id)
        .join(School, School.id == Payslip.school_id)
        .outerjoin(StaffProfile, StaffProfile.user_id == Payslip.user_id)
        .where(Payslip.id == payslip_id)
    )
    row = (await db.execute(scope_payroll(stmt, Payslip, actor))).first()
    if row is None:
        row = (
            await db.execute(
                stmt.where(
                    Payslip.user_id == actor.id,
                    Payslip.school_id == actor.school_id,
                    PayrollRun.status == PayrollStatus.FINALISED,
                )
            )
        ).first()
    if row is None:
        raise not_found("Payslip")
    slip, run, full_name, branch_name, designation, code, school_name = row
    logo = await db.scalar(select(SchoolLogo.data).where(SchoolLogo.school_id == slip.school_id))
    return {
        "school_name": school_name,
        "logo_png": logo,
        "full_name": full_name,
        "employee_code": code,
        "designation": designation,
        "branch_name": branch_name,
        "year": run.year,
        "month": run.month,
        "status": _slip_status(run, slip),
        "gross_paise": slip.gross_paise,
        "deductions_paise": slip.deductions_paise,
        "unpaid_half_days": slip.unpaid_half_days,
        "loss_of_pay_paise": slip.loss_of_pay_paise,
        "net_paise": slip.net_paise,
        "lines": slip.lines,
        "paid_on": slip.paid_on,
        "payment_mode": slip.payment_mode.value if slip.payment_mode else None,
    }
