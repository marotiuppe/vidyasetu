from fastapi import APIRouter

from app.core.deps import CurrentUser, DbSession
from app.modules.dashboard import service
from app.modules.dashboard.schemas import DashboardOut

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
async def get_dashboard(db: DbSession, actor: CurrentUser) -> DashboardOut:
    """Role-shaped summary for the signed-in user. Takes no ids: scope comes from the token."""
    return await service.dashboard(db, actor)
