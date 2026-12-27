from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import DbSession, require_roles
from app.modules.backups import service
from app.modules.backups.schemas import BackupStatus
from app.modules.users.models import Role, User

router = APIRouter(prefix="/backups", tags=["backups"])

# A backup holds every school, so no school role may see or start one.
PlatformAdmin = Annotated[User, Depends(require_roles(Role.SUPER_ADMIN))]


@router.get("", response_model=BackupStatus)
async def get_status(db: DbSession, _: PlatformAdmin) -> BackupStatus:
    return await service.get_status(db)


@router.post("/run", response_model=BackupStatus, status_code=status.HTTP_202_ACCEPTED)
async def run_now(db: DbSession, user: PlatformAdmin) -> BackupStatus:
    await service.start_manual(db, user)
    return await service.get_status(db)
