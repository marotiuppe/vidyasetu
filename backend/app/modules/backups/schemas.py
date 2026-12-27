from pydantic import BaseModel, ConfigDict

from app.core.schema_types import UtcDateTime


class BackupRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    started_at: UtcDateTime
    finished_at: UtcDateTime | None
    status: str
    trigger: str
    size_bytes: int | None
    rows: int | None
    error: str | None


class BackupStatus(BaseModel):
    configured: bool
    missing: list[str]
    enabled: bool
    running: bool
    retention_days: int
    last_success: BackupRunOut | None
    runs: list[BackupRunOut]
