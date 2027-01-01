import enum
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utcnow

# All money is stored as integer paise (never floats).


class PaymentMethod(enum.StrEnum):
    CASH = "cash"
    UPI = "upi"
    CARD = "card"
    BANK = "bank"
    CHEQUE = "cheque"
    ONLINE = "online"


class PaymentStatus(enum.StrEnum):
    RECEIVED = "received"
    REVERSED = "reversed"


def _enum(e: type[enum.StrEnum], length: int = 20) -> Enum:
    return Enum(e, native_enum=False, length=length, values_callable=lambda x: [m.value for m in x])


class FeeHead(TimestampMixin, Base):
    """A school-wide kind of fee (tuition, transport, ...)."""

    __tablename__ = "fee_heads"
    __table_args__ = (
        UniqueConstraint("school_id", "name_key"),
        UniqueConstraint("id", "school_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(ForeignKey("schools.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    name_key: Mapped[str] = mapped_column(String(100))  # lower-cased name, for uniqueness
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class FeeStructureItem(TimestampMixin, Base):
    """What one class pays for one fee head in one academic year."""

    __tablename__ = "fee_structure_items"
    __table_args__ = (
        UniqueConstraint("academic_year_id", "class_id", "fee_head_id"),
        ForeignKeyConstraint(["class_id", "branch_id"], ["classes.id", "classes.branch_id"]),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        ForeignKeyConstraint(["fee_head_id", "school_id"], ["fee_heads.id", "fee_heads.school_id"]),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"), index=True)
    class_id: Mapped[int] = mapped_column(index=True)
    fee_head_id: Mapped[int] = mapped_column(index=True)
    amount_paise: Mapped[int] = mapped_column(BigInteger)


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("school_id", "invoice_no"),
        UniqueConstraint("student_id", "academic_year_id", "title"),
        UniqueConstraint("id", "branch_id"),
        UniqueConstraint("id", "student_id"),
        ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        Index("ix_invoices_school_branch", "school_id", "branch_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column()
    branch_id: Mapped[int] = mapped_column()
    student_id: Mapped[int] = mapped_column(index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"), index=True)
    invoice_no: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(100))
    due_date: Mapped[date] = mapped_column(Date, index=True)
    gross_paise: Mapped[int] = mapped_column(BigInteger)
    discount_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    discount_reason: Mapped[str | None] = mapped_column(String(200))
    status_cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    cancel_reason: Mapped[str | None] = mapped_column(String(200))
    # Part of the balance moved to the next academic year by a year-end promotion (see
    # modules/promotion). It is no longer due here; the carry-over invoice holds it.
    carried_forward_paise: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0"
    )
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), index=True
    )
    fee_head_id: Mapped[int | None] = mapped_column(ForeignKey("fee_heads.id"))
    description: Mapped[str] = mapped_column(String(150))
    amount_paise: Mapped[int] = mapped_column(BigInteger)


class Payment(TimestampMixin, Base):
    """A payment against an invoice. Never deleted; a wrong one is reversed."""

    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("school_id", "receipt_no"),
        ForeignKeyConstraint(["invoice_id", "branch_id"], ["invoices.id", "invoices.branch_id"]),
        ForeignKeyConstraint(["invoice_id", "student_id"], ["invoices.id", "invoices.student_id"]),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        Index("ix_payments_school_paid_on", "school_id", "paid_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column()
    branch_id: Mapped[int] = mapped_column(index=True)
    invoice_id: Mapped[int] = mapped_column(index=True)
    student_id: Mapped[int] = mapped_column(index=True)
    receipt_no: Mapped[str] = mapped_column(String(30))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    method: Mapped[PaymentMethod] = mapped_column(_enum(PaymentMethod))
    reference: Mapped[str | None] = mapped_column(String(100))
    paid_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[PaymentStatus] = mapped_column(
        _enum(PaymentStatus), default=PaymentStatus.RECEIVED
    )
    reversed_reason: Mapped[str | None] = mapped_column(String(200))
    reversed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class ConcessionKind(enum.StrEnum):
    PERCENT = "percent"  # value in basis points (2500 = 25%)
    FIXED = "fixed"  # value in paise


class FeeConcession(TimestampMixin, Base):
    """A scholarship or concession for one student in one academic year.

    Applied only when invoices are generated (never retroactively). `fee_head_id` None means the
    whole invoice; otherwise only that head's lines are discounted.
    """

    __tablename__ = "fee_concessions"
    __table_args__ = (
        UniqueConstraint("student_id", "academic_year_id", "name"),
        ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        ForeignKeyConstraint(["fee_head_id", "school_id"], ["fee_heads.id", "fee_heads.school_id"]),
        Index("ix_fee_concessions_school_student", "school_id", "student_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(ForeignKey("schools.id"), index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    student_id: Mapped[int] = mapped_column()
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[ConcessionKind] = mapped_column(_enum(ConcessionKind))
    value: Mapped[int] = mapped_column(BigInteger)
    fee_head_id: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class FeeReminder(Base):
    """A record that a family was reminded about dues. Nothing is sent by the app yet (manual)."""

    __tablename__ = "fee_reminders"
    __table_args__ = (
        ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        ForeignKeyConstraint(["invoice_id", "student_id"], ["invoices.id", "invoices.student_id"]),
        Index("ix_fee_reminders_school_student", "school_id", "student_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(ForeignKey("schools.id"), index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    student_id: Mapped[int] = mapped_column()
    invoice_id: Mapped[int | None] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(20), default="manual")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FeeReceiptStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class FeeReceiptSubmission(Base):
    """A parent's upload of a UPI or bank transfer screenshot against one invoice.

    Nothing is approved automatically: a person with payment rights approves (which records a
    Payment) or rejects it. A rejected row never blocks a new upload of the same UTR or image.
    """

    __tablename__ = "fee_receipt_submissions"
    __table_args__ = (
        ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        ForeignKeyConstraint(["invoice_id", "branch_id"], ["invoices.id", "invoices.branch_id"]),
        ForeignKeyConstraint(["invoice_id", "student_id"], ["invoices.id", "invoices.student_id"]),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        # Duplicate protection: one open (not rejected) submission per UTR and per image per school.
        Index(
            "uq_fee_receipts_school_utr_open",
            "school_id",
            "utr_number",
            unique=True,
            sqlite_where=text("status <> 'rejected'"),
            postgresql_where=text("status <> 'rejected'"),
        ),
        Index(
            "uq_fee_receipts_school_sha_open",
            "school_id",
            "image_sha256",
            unique=True,
            sqlite_where=text("status <> 'rejected'"),
            postgresql_where=text("status <> 'rejected'"),
        ),
        Index("ix_fee_receipts_invoice_status", "invoice_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(ForeignKey("schools.id"), index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    student_id: Mapped[int] = mapped_column(index=True)
    invoice_id: Mapped[int] = mapped_column(index=True)
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # Re-encoded by Pillow on upload (metadata stripped); see modules/fees/receipts.py.
    image: Mapped[bytes] = mapped_column(LargeBinary)
    content_type: Mapped[str] = mapped_column(String(20))
    image_sha256: Mapped[str] = mapped_column(String(64))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    utr_number: Mapped[str] = mapped_column(String(35))  # upper-case letters and digits
    paid_on: Mapped[date] = mapped_column(Date)
    status: Mapped[FeeReceiptStatus] = mapped_column(
        _enum(FeeReceiptStatus), default=FeeReceiptStatus.PENDING
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(200))
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
