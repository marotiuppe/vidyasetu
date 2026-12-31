from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import CurrentUser, DbSession
from app.core.errors import ApiError
from app.modules.dashboard import service
from app.modules.dashboard.schemas import DashboardOut, ViewablePersonOut
from app.modules.users.models import Role

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
async def get_dashboard(
    db: DbSession,
    actor: CurrentUser,
    view: Role | None = None,
    user_id: int | None = None,
    branch_id: int | None = None,
) -> DashboardOut:
    """Summary for the signed-in user. With `view` and `user_id`, a senior role reads the
    dashboard of someone below them; the id is only looked up inside the caller's own scope.
    With `branch_id` the school owner sees one branch of their own school."""
    if branch_id is not None:
        if view is not None or user_id is not None:
            raise ApiError(422, "Give a branch or a person, not both", "validation_error")
        return await service.branch_dashboard(db, actor, branch_id)
    if view is None and user_id is None:
        return await service.dashboard(db, actor)
    if view is None or user_id is None:
        raise ApiError(422, "Give both view and user_id", "validation_error")
    return await service.view_as(db, actor, view, user_id)


@router.get("/people", response_model=list[ViewablePersonOut])
async def viewable_people(
    db: DbSession,
    actor: CurrentUser,
    view: Role,
    q: Annotated[str, Query(max_length=100)] = "",
) -> list[ViewablePersonOut]:
    return await service.viewable_people(db, actor, view, q.strip())
