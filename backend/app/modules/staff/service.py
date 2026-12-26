"""Staff directory, employment profiles and leave types."""

from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import scope_branches, scope_staff_directory, scope_tenant
from app.modules.attendance.service import STAFF_ROLES
from app.modules.branches.models import Branch
from app.modules.staff.common import (
    commit_or_conflict,
    conflict,
    directory_user,
    not_found,
    unprocessable,
)
from app.modules.staff.models import LeaveType, StaffProfile
from app.modules.staff.schemas import LeaveTypeIn, LeaveTypePatch, ProfileIn, StaffOut, StaffPage
from app.modules.users.models import Role, User


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _staff_out(user: User, profile: StaffProfile | None, branch_name: str | None) -> StaffOut:
    return StaffOut(
        user_id=user.id,
        full_name=user.full_name,
        username=user.username,
        role=user.role.value,
        branch_id=user.branch_id,
        branch_name=branch_name,
        phone=user.phone,
        employee_code=profile.employee_code if profile else None,
        designation=profile.designation if profile else None,
        department=profile.department if profile else None,
        joining_date=profile.joining_date if profile else None,
        leaving_date=profile.leaving_date if profile else None,
        qualification=profile.qualification if profile else None,
        date_of_birth=profile.date_of_birth if profile else None,
        address=profile.address if profile else None,
        emergency_contact=profile.emergency_contact if profile else None,
    )


def _joined(*cols: Any) -> Select[Any]:
    """Users with their optional staff profile and branch name."""
    return (
        select(*cols)
        .select_from(User)
        .outerjoin(StaffProfile, StaffProfile.user_id == User.id)
        .outerjoin(Branch, Branch.id == User.branch_id)
    )


def _directory(stmt: Select[Any], actor: User, q: str | None, branch_id: int | None) -> Select[Any]:
    """Active staff members in the actor's directory reach, optionally filtered."""
    stmt = scope_staff_directory(stmt, actor).where(
        User.role.in_(STAFF_ROLES), User.is_active.is_(True)
    )
    if q:
        pattern = _like(q)
        stmt = stmt.where(
            or_(
                User.full_name.ilike(pattern, escape="\\"),
                User.username.ilike(pattern, escape="\\"),
                StaffProfile.employee_code.ilike(pattern, escape="\\"),
            )
        )
    if branch_id is not None:
        stmt = stmt.where(User.branch_id == branch_id)
    return stmt


async def _branch_filter(db: AsyncSession, actor: User, branch_id: int | None) -> int | None:
    """The directory's branch filter. Only the school owner names a branch; the others are already
    limited to their own, so naming any other branch is outside their reach (404)."""
    if actor.role != Role.SCHOOL_OWNER:
        if branch_id is not None and branch_id != actor.branch_id:
            raise not_found("Branch")
        return None
    if branch_id is None:
        return None
    branch: Branch | None = await db.scalar(
        scope_branches(select(Branch), actor).where(Branch.id == branch_id)
    )
    if branch is None:
        raise not_found("Branch")
    return branch.id


async def list_staff(
    db: AsyncSession,
    actor: User,
    *,
    q: str | None,
    branch_id: int | None,
    page: int,
    page_size: int,
) -> StaffPage:
    branch = await _branch_filter(db, actor, branch_id)
    total = await db.scalar(_directory(_joined(func.count(User.id)), actor, q, branch))
    stmt = (
        _directory(_joined(User, StaffProfile, Branch.name), actor, q, branch)
        .order_by(User.full_name, User.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).all()
    return StaffPage(
        items=[_staff_out(user, profile, name) for user, profile, name in rows],
        total=int(total or 0),
        page=page,
        page_size=page_size,
    )


async def get_staff(db: AsyncSession, actor: User, user_id: int) -> StaffOut:
    """Own record (any staff member) or a record inside the directory reach."""
    stmt = _joined(User, StaffProfile, Branch.name).where(
        User.id == user_id, User.role.in_(STAFF_ROLES), User.is_active.is_(True)
    )
    if user_id != actor.id or actor.role not in STAFF_ROLES:
        stmt = scope_staff_directory(stmt, actor)
    row = (await db.execute(stmt)).first()
    if row is None:
        raise not_found("Staff member")
    user, profile, name = row
    return _staff_out(user, profile, name)


async def save_profile(db: AsyncSession, actor: User, user_id: int, data: ProfileIn) -> StaffOut:
    """Replaces the staff member's profile. The profile follows the user's current branch."""
    user = await directory_user(db, actor, user_id)
    if user.branch_id is None or user.school_id is None:
        raise unprocessable("This staff member has no branch", "no_branch")
    profile = await db.scalar(select(StaffProfile).where(StaffProfile.user_id == user.id))
    if profile is None:
        profile = StaffProfile(school_id=user.school_id, branch_id=user.branch_id, user_id=user.id)
        db.add(profile)
    profile.branch_id = user.branch_id
    for name in ProfileIn.model_fields:
        setattr(profile, name, getattr(data, name))
    await commit_or_conflict(
        db, "This employee code is already used in your school", "employee_code_taken"
    )
    await db.refresh(profile)
    branch_name = await db.scalar(select(Branch.name).where(Branch.id == user.branch_id))
    return _staff_out(user, profile, branch_name)


# ---- leave types ----


async def list_leave_types(db: AsyncSession, actor: User) -> list[LeaveType]:
    rows = await db.scalars(
        scope_tenant(select(LeaveType), LeaveType, actor).order_by(LeaveType.name, LeaveType.id)
    )
    return list(rows)


async def _name_taken(db: AsyncSession, school_id: int, name: str, except_id: int | None) -> bool:
    """Leave type names are unique per school ignoring case ("Casual" and "casual" clash)."""
    stmt = select(LeaveType.id).where(
        LeaveType.school_id == school_id, func.lower(LeaveType.name) == name.lower()
    )
    if except_id is not None:
        stmt = stmt.where(LeaveType.id != except_id)
    return await db.scalar(stmt) is not None


_NAME_TAKEN = "A leave type with this name already exists"


async def create_leave_type(db: AsyncSession, actor: User, data: LeaveTypeIn) -> LeaveType:
    if actor.school_id is None:
        raise not_found("Leave type")
    if await _name_taken(db, actor.school_id, data.name, None):
        raise conflict(_NAME_TAKEN, "leave_type_exists")
    leave_type = LeaveType(
        school_id=actor.school_id,
        name=data.name,
        days_per_year=data.days_per_year,
        is_paid=data.is_paid,
        is_active=data.is_active,
    )
    db.add(leave_type)
    await commit_or_conflict(db, _NAME_TAKEN, "leave_type_exists")
    await db.refresh(leave_type)
    return leave_type


async def update_leave_type(
    db: AsyncSession, actor: User, leave_type_id: int, data: LeaveTypePatch
) -> LeaveType:
    leave_type: LeaveType | None = await db.scalar(
        scope_tenant(select(LeaveType), LeaveType, actor).where(LeaveType.id == leave_type_id)
    )
    if leave_type is None:
        raise not_found("Leave type")
    if data.name is not None and await _name_taken(
        db, leave_type.school_id, data.name, leave_type.id
    ):
        raise conflict(_NAME_TAKEN, "leave_type_exists")
    for name in data.model_fields_set:
        setattr(leave_type, name, getattr(data, name))
    await commit_or_conflict(db, _NAME_TAKEN, "leave_type_exists")
    await db.refresh(leave_type)
    return leave_type
