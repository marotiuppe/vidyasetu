from collections.abc import Awaitable
from datetime import date
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import scope_branches, scope_tenant
from app.db.base import Base
from app.modules.academics.models import AcademicYear, SchoolClass, Section
from app.modules.academics.schemas import (
    AcademicYearCreate,
    AcademicYearUpdate,
    ClassCreate,
    ClassUpdate,
    SectionCreate,
    SectionUpdate,
)
from app.modules.audit import service as audit
from app.modules.branches.models import Branch
from app.modules.schools.models import School
from app.modules.users.models import Role, User


def _not_found(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


def _changed(changes: dict[str, Any]) -> str:
    """Names of the fields an update touched (never their values)."""
    return ",".join(sorted(changes))


async def _commit(
    db: AsyncSession, conflict: str, audit_row: Awaitable[None] | None = None
) -> None:
    try:
        if audit_row is not None:
            await audit_row
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail=conflict) from None


async def _get_scoped(db: AsyncSession, actor: User, model: Any, item_id: int, what: str) -> Any:
    item = await db.scalar(scope_tenant(select(model), model, actor).where(model.id == item_id))
    if item is None:
        raise _not_found(what)
    return item


# ---- academic years (school-wide) ----


async def list_years(db: AsyncSession, actor: User) -> list[AcademicYear]:
    stmt = scope_tenant(select(AcademicYear), AcademicYear, actor)
    return list(await db.scalars(stmt.order_by(AcademicYear.start_date.desc())))


async def _clear_current(db: AsyncSession, school_id: int, except_id: int | None) -> None:
    stmt = update(AcademicYear).where(AcademicYear.school_id == school_id)
    if except_id is not None:
        stmt = stmt.where(AcademicYear.id != except_id)
    await db.execute(stmt.values(is_current=False))


async def _check_overlap(
    db: AsyncSession, school_id: int, start: date, end: date, except_id: int | None = None
) -> None:
    stmt = select(AcademicYear.name).where(
        AcademicYear.school_id == school_id,
        AcademicYear.start_date <= end,
        AcademicYear.end_date >= start,
    )
    if except_id is not None:
        stmt = stmt.where(AcademicYear.id != except_id)
    other = await db.scalar(stmt.limit(1))
    if other is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail=f"These dates overlap the academic year {other}"
        )


async def create_year(db: AsyncSession, actor: User, data: AcademicYearCreate) -> AcademicYear:
    school_id = data.school_id if actor.role == Role.SUPER_ADMIN else actor.school_id
    if school_id is None or await db.get(School, school_id) is None:
        raise _not_found("School")
    await _check_overlap(db, school_id, data.start_date, data.end_date)
    year = AcademicYear(
        school_id=school_id,
        name=data.name,
        start_date=data.start_date,
        end_date=data.end_date,
        is_current=data.is_current,
    )
    db.add(year)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Academic year name already used"
        ) from None
    if data.is_current:
        await _clear_current(db, school_id, year.id)
    await _commit(
        db,
        "Academic year name already used",
        audit.record(
            db, actor, "academic_year.created", "academic_year", year.id,
            detail={"is_current": data.is_current}, school_id=school_id, branch_id=None,
        ),
    )
    return year


async def update_year(
    db: AsyncSession, actor: User, year_id: int, data: AcademicYearUpdate
) -> AcademicYear:
    year: AcademicYear = await _get_scoped(db, actor, AcademicYear, year_id, "Academic year")
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(year, field, value)
    if year.end_date <= year.start_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The end date must be after the start date"
        )
    if "start_date" in changes or "end_date" in changes:
        with db.no_autoflush:
            await _check_overlap(db, year.school_id, year.start_date, year.end_date, year.id)
    if year.is_current:
        await _clear_current(db, year.school_id, year.id)
    await _commit(
        db,
        "Academic year name already used",
        audit.record(
            db, actor, "academic_year.updated", "academic_year", year.id,
            detail={"changed": _changed(changes)}, school_id=year.school_id, branch_id=None,
        ),
    )
    return year


# ---- classes (per branch) ----


async def list_classes(db: AsyncSession, actor: User, branch_id: int | None) -> list[SchoolClass]:
    stmt = scope_tenant(select(SchoolClass), SchoolClass, actor)
    if branch_id is not None:
        stmt = stmt.where(SchoolClass.branch_id == branch_id)
    return list(await db.scalars(stmt.order_by(SchoolClass.branch_id, SchoolClass.level)))


async def create_class(db: AsyncSession, actor: User, data: ClassCreate) -> SchoolClass:
    branch_id = actor.branch_id if actor.branch_id is not None else data.branch_id
    if branch_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="branch_id required")
    branch = await db.scalar(scope_branches(select(Branch), actor).where(Branch.id == branch_id))
    if branch is None:
        raise _not_found("Branch")
    school_class = SchoolClass(
        school_id=branch.school_id, branch_id=branch.id, name=data.name, level=data.level
    )
    db.add(school_class)
    try:
        await db.flush()
        await audit.record(
            db, actor, "school_class.created", "school_class", school_class.id,
            school_id=branch.school_id, branch_id=branch.id,
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="A class with this level already exists in the branch"
        ) from None
    return school_class


async def update_class(
    db: AsyncSession, actor: User, class_id: int, data: ClassUpdate
) -> SchoolClass:
    school_class: SchoolClass = await _get_scoped(db, actor, SchoolClass, class_id, "Class")
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(school_class, field, value)
    await _commit(
        db,
        "A class with this level already exists in the branch",
        audit.record(
            db, actor, "school_class.updated", "school_class", school_class.id,
            detail={"changed": _changed(changes)},
            school_id=school_class.school_id, branch_id=school_class.branch_id,
        ),
    )
    return school_class


# ---- sections (per class) ----


async def list_sections(db: AsyncSession, actor: User, class_id: int | None) -> list[Section]:
    stmt = scope_tenant(select(Section), Section, actor)
    if class_id is not None:
        stmt = stmt.where(Section.class_id == class_id)
    return list(await db.scalars(stmt.order_by(Section.class_id, Section.name)))


async def create_section(db: AsyncSession, actor: User, data: SectionCreate) -> Section:
    school_class: SchoolClass = await _get_scoped(db, actor, SchoolClass, data.class_id, "Class")
    section = Section(
        school_id=school_class.school_id,
        branch_id=school_class.branch_id,
        class_id=school_class.id,
        name=data.name,
    )
    db.add(section)
    try:
        await db.flush()
        await audit.record(
            db, actor, "section.created", "section", section.id,
            school_id=section.school_id, branch_id=section.branch_id,
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Section already exists in this class"
        ) from None
    return section


async def update_section(
    db: AsyncSession, actor: User, section_id: int, data: SectionUpdate
) -> Section:
    section: Section = await _get_scoped(db, actor, Section, section_id, "Section")
    section.name = data.name
    await _commit(
        db,
        "Section already exists in this class",
        audit.record(
            db, actor, "section.updated", "section", section.id,
            detail={"changed": "name"}, school_id=section.school_id, branch_id=section.branch_id,
        ),
    )
    return section


# ---- delete (only what nothing else uses) ----


async def _is_used(db: AsyncSession, table: str, item_id: int) -> bool:
    """True when any row anywhere points at `table`.id. Checked here because SQLite does not
    enforce foreign keys and some of them would cascade."""
    for other in Base.metadata.sorted_tables:
        for fk in other.foreign_keys:
            if fk.column.table.name == table and fk.column.name == "id":
                if await db.scalar(select(fk.parent).where(fk.parent == item_id).limit(1)):
                    return True
    return False


async def _delete(db: AsyncSession, actor: User, item: Any, kind: str, label: str) -> None:
    if await _is_used(db, item.__tablename__, item.id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"This {label} is in use, so it cannot be deleted",
        )
    await db.delete(item)
    await _commit(
        db,
        f"This {label} is in use, so it cannot be deleted",
        audit.record(
            db, actor, f"{kind}.deleted", kind, item.id,
            school_id=item.school_id, branch_id=getattr(item, "branch_id", None),
        ),
    )


async def delete_year(db: AsyncSession, actor: User, year_id: int) -> None:
    year = await _get_scoped(db, actor, AcademicYear, year_id, "Academic year")
    await _delete(db, actor, year, "academic_year", "academic year")


async def delete_class(db: AsyncSession, actor: User, class_id: int) -> None:
    school_class = await _get_scoped(db, actor, SchoolClass, class_id, "Class")
    await _delete(db, actor, school_class, "class", "class")


async def delete_section(db: AsyncSession, actor: User, section_id: int) -> None:
    section = await _get_scoped(db, actor, Section, section_id, "Section")
    await _delete(db, actor, section, "section", "section")
