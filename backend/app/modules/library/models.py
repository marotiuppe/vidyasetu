import enum
from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class CopyStatus(enum.StrEnum):
    AVAILABLE = "available"
    ISSUED = "issued"
    LOST = "lost"
    WITHDRAWN = "withdrawn"


class LoanOutcome(enum.StrEnum):
    RETURNED = "returned"
    LOST = "lost"


def _enum(e: type[enum.StrEnum], length: int = 20) -> Enum:
    return Enum(e, native_enum=False, length=length, values_callable=lambda x: [m.value for m in x])


class LibraryBook(TimestampMixin, Base):
    """A title in a branch's library. Copies of it are the physical books on the shelf."""

    __tablename__ = "library_books"
    __table_args__ = (
        # Lets copies and loans use composite keys that tie them to this book's branch.
        UniqueConstraint("id", "branch_id"),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(200))
    author: Mapped[str | None] = mapped_column(String(200))
    isbn: Mapped[str | None] = mapped_column(String(20))
    category: Mapped[str | None] = mapped_column(String(100))
    publisher: Mapped[str | None] = mapped_column(String(200))
    shelf: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class LibraryCopy(TimestampMixin, Base):
    """One physical copy of a book, identified by its accession number within the branch.

    Copies are never deleted: a copy that is no longer on the shelf is withdrawn.
    """

    __tablename__ = "library_copies"
    __table_args__ = (
        UniqueConstraint("branch_id", "accession_no"),
        UniqueConstraint("id", "branch_id"),
        UniqueConstraint("id", "book_id"),
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        ForeignKeyConstraint(
            ["book_id", "branch_id"], ["library_books.id", "library_books.branch_id"]
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    book_id: Mapped[int] = mapped_column(index=True)
    accession_no: Mapped[str] = mapped_column(String(40))
    status: Mapped[CopyStatus] = mapped_column(_enum(CopyStatus), default=CopyStatus.AVAILABLE)


class LibraryLoan(TimestampMixin, Base):
    """A copy lent to one borrower: a student or a staff member of the book's branch.

    Exactly one of `student_id` and `user_id` is set. A copy has at most one open loan (a loan
    with no `returned_on`), enforced by a partial unique index.
    """

    __tablename__ = "library_loans"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id", "school_id"], ["branches.id", "branches.school_id"]),
        ForeignKeyConstraint(
            ["book_id", "branch_id"], ["library_books.id", "library_books.branch_id"]
        ),
        ForeignKeyConstraint(
            ["copy_id", "branch_id"], ["library_copies.id", "library_copies.branch_id"]
        ),
        ForeignKeyConstraint(
            ["copy_id", "book_id"], ["library_copies.id", "library_copies.book_id"]
        ),
        ForeignKeyConstraint(["student_id", "school_id"], ["students.id", "students.school_id"]),
        CheckConstraint(
            "(student_id IS NULL) <> (user_id IS NULL)", name="ck_library_loans_one_borrower"
        ),
        CheckConstraint("due_on >= issued_on", name="ck_library_loans_dates"),
        CheckConstraint("fine_paise >= 0", name="ck_library_loans_fine"),
        Index(
            "uq_library_loans_open_copy",
            "copy_id",
            unique=True,
            sqlite_where=text("returned_on IS NULL"),
            postgresql_where=text("returned_on IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(index=True)
    branch_id: Mapped[int] = mapped_column(index=True)
    book_id: Mapped[int] = mapped_column(index=True)
    # The partial unique index below also serves lookups by copy.
    copy_id: Mapped[int] = mapped_column()
    student_id: Mapped[int | None] = mapped_column(index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    issued_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    returned_on: Mapped[date | None] = mapped_column(Date)
    outcome: Mapped[LoanOutcome | None] = mapped_column(_enum(LoanOutcome))
    fine_paise: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    fine_paid_on: Mapped[date | None] = mapped_column(Date)
    issued_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    returned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
