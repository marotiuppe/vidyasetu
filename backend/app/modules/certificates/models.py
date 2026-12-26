import enum
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.modules.students.models import StudentStatus


class CertificateType(enum.StrEnum):
    BONAFIDE = "bonafide"
    TRANSFER = "transfer"
    LEAVING = "leaving"


class CertificateStatus(enum.StrEnum):
    ISSUED = "issued"
    CANCELLED = "cancelled"


def _enum(e: type[enum.StrEnum], length: int = 20) -> Enum:
    return Enum(e, native_enum=False, length=length, values_callable=lambda x: [m.value for m in x])


class Certificate(TimestampMixin, Base):
    """A certificate issued to a student (bonafide, transfer or leaving).

    The certificate keeps the branch it was issued in and a snapshot (`data`) of everything it
    printed, so later changes to the student never change an issued certificate.
    """

    __tablename__ = "certificates"
    __table_args__ = (
        UniqueConstraint("school_id", "serial_no"),
        UniqueConstraint("id", "school_id"),
        ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        # At most one issued transfer or leaving certificate per student (school-wide).
        Index(
            "uq_certificates_one_leaving_per_student",
            "student_id",
            unique=True,
            sqlite_where=text("status = 'issued' AND type IN ('transfer', 'leaving')"),
            postgresql_where=text("status = 'issued' AND type IN ('transfer', 'leaving')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    student_id: Mapped[int] = mapped_column(index=True)
    type: Mapped[CertificateType] = mapped_column(_enum(CertificateType))
    serial_no: Mapped[str] = mapped_column(String(40))
    issued_on: Mapped[date] = mapped_column(Date)
    purpose: Mapped[str | None] = mapped_column(String(200))
    leaving_date: Mapped[date | None] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(String(500))
    conduct: Mapped[str | None] = mapped_column(String(300))
    remarks: Mapped[str | None] = mapped_column(String(500))
    # Snapshot of everything printed (names, class, guardians by relation, dates as ISO strings).
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[CertificateStatus] = mapped_column(
        _enum(CertificateStatus), default=CertificateStatus.ISSUED
    )
    # Set only when issuing changed the student's status (mark_left); cancelling restores it.
    previous_student_status: Mapped[StudentStatus | None] = mapped_column(_enum(StudentStatus))
    issued_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    cancelled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    cancel_reason: Mapped[str | None] = mapped_column(String(300))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
