from typing import Any

from pydantic import BaseModel, ConfigDict

from app.core.schema_types import UtcDateTime
from app.modules.notifications.models import AlertEvent


class AlertOut(BaseModel):
    id: int
    event_type: AlertEvent
    params: dict[str, Any]
    student_id: int | None
    student_name: str | None
    created_at: UtcDateTime
    read_at: UtcDateTime | None


class AlertPage(BaseModel):
    items: list[AlertOut]
    total: int
    page: int
    page_size: int
    unread: int


class UnreadOut(BaseModel):
    unread: int


class RuleOut(BaseModel):
    key: AlertEvent
    enabled: bool


class AutomationOut(BaseModel):
    rules: list[RuleOut]
    can_edit: bool


class RuleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class LogItemOut(BaseModel):
    id: int
    event_type: AlertEvent
    recipient_name: str
    student_name: str | None
    created_at: UtcDateTime
    read_at: UtcDateTime | None
    status: str


class LogPage(BaseModel):
    items: list[LogItemOut]
    total: int
    page: int
    page_size: int


class FeeRunOut(BaseModel):
    created: int
