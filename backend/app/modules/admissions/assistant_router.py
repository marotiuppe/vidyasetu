from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.core.deps import CurrentUser, DbSession, require_roles
from app.modules.admissions import assistant_service as service
from app.modules.admissions.assistant_models import LeadStatus
from app.modules.admissions.assistant_schemas import (
    AssistantOut,
    FaqIn,
    FaqOut,
    FaqPatch,
    LeadIn,
    LeadOut,
    LeadPage,
    LeadPatch,
    LeadReference,
)
from app.modules.settings.deps import require_feature
from app.modules.users.models import Role

# Same staff as the admissions module: the owner, management, headmasters and clerks.
_staff = require_roles(Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER, Role.CLERK)

router = APIRouter(
    prefix="/admissions",
    tags=["admissions"],
    dependencies=[Depends(require_feature("admissions")), Depends(_staff)],
)

# Anyone on the internet: no sign-in. Same 404 for an unknown school or a switched-off assistant.
public_router = APIRouter(prefix="/public/schools/{code}", tags=["public"])

SchoolCode = Annotated[str, Path(min_length=1, max_length=200)]


# ---- staff: enquiries ----


@router.get("/leads", response_model=LeadPage)
async def list_leads(
    db: DbSession,
    actor: CurrentUser,
    status_filter: Annotated[LeadStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> LeadPage:
    return await service.list_leads(
        db, actor, status_filter=status_filter, page=page, page_size=page_size
    )


@router.patch("/leads/{lead_id}", response_model=LeadOut)
async def update_lead(
    lead_id: Annotated[int, Path(ge=1)], data: LeadPatch, db: DbSession, actor: CurrentUser
) -> LeadOut:
    return await service.update_lead(db, actor, lead_id, data)


# ---- staff: chat answers ----


@router.get("/faqs", response_model=list[FaqOut])
async def list_faqs(db: DbSession, actor: CurrentUser) -> list[FaqOut]:
    return await service.list_faqs(db, actor)


@router.post("/faqs", response_model=FaqOut, status_code=status.HTTP_201_CREATED)
async def create_faq(data: FaqIn, db: DbSession, actor: CurrentUser) -> FaqOut:
    return await service.create_faq(db, actor, data)


@router.patch("/faqs/{faq_id}", response_model=FaqOut)
async def update_faq(
    faq_id: Annotated[int, Path(ge=1)], data: FaqPatch, db: DbSession, actor: CurrentUser
) -> FaqOut:
    return await service.update_faq(db, actor, faq_id, data)


@router.delete("/faqs/{faq_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_faq(
    faq_id: Annotated[int, Path(ge=1)], db: DbSession, actor: CurrentUser
) -> Response:
    await service.delete_faq(db, actor, faq_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- public chat ----


@public_router.get("/assistant", response_model=AssistantOut)
async def public_assistant(code: SchoolCode, db: DbSession) -> AssistantOut:
    return await service.public_assistant(db, code)


@public_router.post(
    "/leads", response_model=LeadReference, status_code=status.HTTP_201_CREATED
)
async def submit_lead(code: SchoolCode, data: LeadIn, db: DbSession) -> LeadReference:
    return await service.submit_lead(db, code, data)
