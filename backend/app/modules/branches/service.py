from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import scope_branches
from app.modules.audit import service as audit
from app.modules.branches.models import Branch
from app.modules.branches.schemas import BranchCreate, BranchUpdate
from app.modules.schools.models import School
from app.modules.users.models import Role, User


async def list_branches(db: AsyncSession, actor: User) -> list[Branch]:
    result = await db.scalars(scope_branches(select(Branch), actor).order_by(Branch.id))
    return list(result)


async def get_branch(db: AsyncSession, actor: User, branch_id: int) -> Branch:
    branch: Branch | None = await db.scalar(
        scope_branches(select(Branch), actor).where(Branch.id == branch_id)
    )
    if branch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Branch not found")
    return branch


async def _check_name(
    db: AsyncSession, school_id: int, name: str, except_id: int | None = None
) -> None:
    rows = await db.execute(
        select(Branch.id, Branch.name).where(Branch.school_id == school_id)
    )
    wanted = name.casefold()
    if any(i != except_id and n.casefold() == wanted for i, n in rows):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Branch name already used")


async def create_branch(db: AsyncSession, actor: User, data: BranchCreate) -> Branch:
    school_id = data.school_id if actor.role == Role.SUPER_ADMIN else actor.school_id
    if school_id is None or await db.get(School, school_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="School not found")
    await _check_name(db, school_id, data.name)
    branch = Branch(school_id=school_id, name=data.name, code=data.code)
    db.add(branch)
    try:
        await db.flush()
        # School-level event: no branch on the row, so branch managers do not see it.
        await audit.record(
            db, actor, "branch.created", "branch", branch.id, school_id=school_id, branch_id=None
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Branch code already used") from None
    return branch


async def update_branch(
    db: AsyncSession, actor: User, branch_id: int, data: BranchUpdate
) -> Branch:
    branch = await get_branch(db, actor, branch_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") and changes["name"] != branch.name:
        await _check_name(db, branch.school_id, changes["name"], branch.id)
    for field, value in changes.items():
        setattr(branch, field, value)
    await audit.record(
        db, actor, "branch.updated", "branch", branch.id,
        detail={"changed": ",".join(sorted(changes))},
        school_id=branch.school_id, branch_id=branch.id,
    )
    await db.commit()
    return branch
