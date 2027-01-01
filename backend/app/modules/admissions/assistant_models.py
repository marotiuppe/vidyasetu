"""Admission assistant (no AI): the school's own questions and answers, and the enquiries the public
chat collects for staff to follow up."""

import enum
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

# JSON on SQLite (dev), JSONB on PostgreSQL (production).
JSON_LIST = JSON().with_variant(JSONB(), "postgresql")


class LeadStatus(enum.StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    VISIT_SCHEDULED = "visit_scheduled"
    VISITED = "visited"
    ADMITTED = "admitted"
    CLOSED = "closed"


# Leads still being worked on: a repeat enquiry for the same child is not added again.
OPEN_LEAD_STATUSES = (
    LeadStatus.NEW,
    LeadStatus.CONTACTED,
    LeadStatus.VISIT_SCHEDULED,
    LeadStatus.VISITED,
)


class AdmissionFaq(TimestampMixin, Base):
    """A question and answer the public chat can give. `branch_id` null means every branch."""

    __tablename__ = "admission_faqs"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        Index("ix_admission_faqs_school_branch", "school_id", "branch_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(ForeignKey("schools.id"), index=True)
    branch_id: Mapped[int | None] = mapped_column()
    question: Mapped[str] = mapped_column(String(300))
    answer: Mapped[str] = mapped_column(Text)
    keywords: Mapped[str | None] = mapped_column(String(300))
    language: Mapped[str] = mapped_column(String(2), default="en")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class AdmissionLead(TimestampMixin, Base):
    """An enquiry collected by the public admission chat. Contains personal data of a minor's
    family: scoped by school and branch, never logged."""

    __tablename__ = "admission_leads"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        ForeignKeyConstraint(["class_id", "branch_id"], ["classes.id", "classes.branch_id"]),
        Index("ix_admission_leads_school_created", "school_id", "created_at"),
        Index("ix_admission_leads_school_status", "school_id", "lead_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(ForeignKey("schools.id"), index=True)
    branch_id: Mapped[int | None] = mapped_column(index=True)
    class_id: Mapped[int | None] = mapped_column()
    parent_name: Mapped[str] = mapped_column(String(200))
    student_name: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(20))
    preferred_visit_date: Mapped[date | None] = mapped_column(Date)
    chat_history: Mapped[list[str]] = mapped_column(JSON_LIST, default=list)
    lead_status: Mapped[LeadStatus] = mapped_column(
        Enum(
            LeadStatus,
            native_enum=False,
            length=20,
            values_callable=lambda x: [m.value for m in x],
        ),
        default=LeadStatus.NEW,
    )
    note: Mapped[str | None] = mapped_column(Text)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

