"""In-app alerts. One row is one alert delivered to one user: it is that user's inbox entry and
also the delivery log that school staff read on the Automation page.

Rows hold no personal data: the params are school facts (titles, amounts, receipt numbers), and
names are looked up through the student and user ids when a list is shown.
"""

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class AlertEvent(enum.StrEnum):
    ATTENDANCE_ABSENT = "attendance_absent"
    HOMEWORK = "homework"
    NOTICE = "notice"
    RESULT_PUBLISHED = "result_published"
    FEE_PAYMENT = "fee_payment"
    FEE_DUE = "fee_due"


class AlertStatus(enum.StrEnum):
    SENT = "sent"
    # Set when the reason for the alert no longer holds (for example a child marked present again).
    CANCELLED = "cancelled"


def _enum(e: type[enum.StrEnum], length: int) -> Enum:
    return Enum(e, native_enum=False, length=length, values_callable=lambda x: [m.value for m in x])


class NotificationLog(Base):
    __tablename__ = "notification_logs"
    __table_args__ = (
        UniqueConstraint(
            "recipient_user_id", "dedupe_key", name="uq_notification_logs_recipient_key"
        ),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        Index("ix_notification_logs_school_event", "school_id", "event_type", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    # The branch of the student concerned (or of the event); NULL for a school-wide notice
    # recipient who has no student in a branch.
    branch_id: Mapped[int | None] = mapped_column()
    recipient_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[int | None] = mapped_column()
    event_type: Mapped[AlertEvent] = mapped_column(_enum(AlertEvent, 30))
    # Only "app" for now; SMS, WhatsApp and email adapters will add other channels.
    channel: Mapped[str] = mapped_column(String(10), default="app")
    # Makes one alert per recipient and event, so repeated runs never send it twice.
    dedupe_key: Mapped[str] = mapped_column(String(120))
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[AlertStatus] = mapped_column(_enum(AlertStatus, 12), default=AlertStatus.SENT)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
