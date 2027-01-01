from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.core.deps import CurrentUser, DbSession
from app.modules.notifications import service
from app.modules.notifications.models import AlertEvent
from app.modules.notifications.schemas import (
    AlertPage,
    AutomationOut,
    FeeRunOut,
    LogPage,
    RuleIn,
    UnreadOut,
)

# The signed-in user's own inbox. Fixed paths are declared before the `/{alert_id}` route.
router = APIRouter(prefix="/notifications", tags=["notifications"])

# School switches for the automatic alerts, and their delivery log.
automation_router = APIRouter(prefix="/automation", tags=["automation"])


@router.get("", response_model=AlertPage)
async def list_alerts(
    db: DbSession,
    actor: CurrentUser,
    unread_only: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> AlertPage:
    return await service.list_alerts(
        db, actor, unread_only=unread_only, page=page, page_size=page_size
    )


@router.get("/unread-count", response_model=UnreadOut)
async def unread_count(db: DbSession, actor: CurrentUser) -> UnreadOut:
    return UnreadOut(unread=await service.unread_count(db, actor))


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def read_all(db: DbSession, actor: CurrentUser) -> Response:
    await service.mark_all_read(db, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{alert_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(alert_id: int, db: DbSession, actor: CurrentUser) -> Response:
    await service.mark_read(db, actor, alert_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@automation_router.get("", response_model=AutomationOut)
async def get_automation(db: DbSession, actor: CurrentUser) -> AutomationOut:
    return await service.automation_rules(db, actor)


@automation_router.put("/rules/{key}", response_model=AutomationOut)
async def set_rule(
    key: AlertEvent, data: RuleIn, db: DbSession, actor: CurrentUser
) -> AutomationOut:
    return await service.set_rule(db, actor, key, data.enabled)


# Fixed paths first: the log and the run endpoints are not rules.
@automation_router.get("/log", response_model=LogPage)
async def delivery_log(
    db: DbSession,
    actor: CurrentUser,
    event_type: AlertEvent | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> LogPage:
    return await service.delivery_log(
        db, actor, event_type=event_type, page=page, page_size=page_size
    )


@automation_router.post("/fee-reminders/run", response_model=FeeRunOut)
async def run_fee_reminders(db: DbSession, actor: CurrentUser) -> FeeRunOut:
    return await service.run_fee_reminders(db, actor)
