"""Library: titles, copies, loans, fines and the loan rules.

Scope comes from the token (`app/core/tenant.py`). Ids in paths and bodies are looked up inside
that scope and answer 404 outside it. Managers (owner, management, headmaster, clerk) run their
branch's library; the school owner runs the whole school. Teachers, accountants and families read
the catalogue, and everyone with a login reads their own loans only. Days are IST calendar days,
money is integer paise, and issue, return, loss and fine payment are audited without names.
"""

import enum
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import status
from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.tenant import (
    LIBRARY_MANAGE_ROLES,
    AnySelect,
    scope_library_books,
    scope_library_manage,
    scope_library_own_loans,
    scope_staff_directory,
    scope_students,
)
from app.modules.attendance.service import STAFF_ROLES
from app.modules.audit import service as audit
from app.modules.branches.models import Branch
from app.modules.library.models import (
    CopyStatus,
    LibraryBook,
    LibraryCopy,
    LibraryLoan,
    LoanOutcome,
)
from app.modules.library.schemas import (
    BookDetail,
    BookIn,
    BookOut,
    BookPage,
    BookPatch,
    BorrowerOut,
    CopiesIn,
    CopyOut,
    CopyPatch,
    LoanIn,
    LoanOut,
    LoanPage,
    ReturnIn,
    RulesOut,
)
from app.modules.schools.models import School
from app.modules.settings import service as settings_service
from app.modules.students.models import Student, StudentStatus
from app.modules.users.models import Role, User

IST = timezone(timedelta(hours=5, minutes=30))  # no DST, so a fixed offset is exact
RULE_KEYS = ("library.loan_days", "library.max_loans", "library.fine_per_day_paise")
LIVE_COPY = (CopyStatus.AVAILABLE, CopyStatus.ISSUED)  # copies counted in a title's total
SEARCH_LIMIT = 20


class LoanView(enum.StrEnum):
    OPEN = "open"
    OVERDUE = "overdue"
    RETURNED = "returned"
    FINES = "fines"


# ---- errors and helpers ----


def _not_found(what: str) -> ApiError:
    return ApiError(status.HTTP_404_NOT_FOUND, f"{what} not found", "not_found")


def _unprocessable(detail: str, code: str) -> ApiError:
    return ApiError(422, detail, code)


def _conflict(detail: str, code: str) -> ApiError:
    return ApiError(status.HTTP_409_CONFLICT, detail, code)


def _forbidden() -> ApiError:
    return ApiError(status.HTTP_403_FORBIDDEN, "Not allowed", "forbidden")


def today() -> date:
    return datetime.now(IST).date()


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _unique_accessions(numbers: Iterable[str]) -> list[str]:
    """Accession numbers sent in one request must be distinct (they are trimmed by the schema)."""
    out = list(numbers)
    if len(set(out)) != len(out):
        raise _unprocessable(
            "An accession number is repeated in this request", "duplicate_accession"
        )
    return out


async def _ensure_accessions_free(db: AsyncSession, branch_id: int, numbers: list[str]) -> None:
    if not numbers:
        return
    taken = await db.scalar(
        select(LibraryCopy.id)
        .where(LibraryCopy.branch_id == branch_id, LibraryCopy.accession_no.in_(numbers))
        .limit(1)
    )
    if taken is not None:
        raise _conflict("An accession number is already used in this branch", "accession_taken")


async def _commit_or_conflict(db: AsyncSession, detail: str, code: str) -> None:
    """Flush and commit; a unique clash from a concurrent write becomes a 409."""
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _conflict(detail, code) from None
    await db.commit()


async def _rules(db: AsyncSession, school_id: int) -> dict[str, int]:
    values = await settings_service.resolve_many(
        db, RULE_KEYS, settings_service.Ctx(school_id=school_id)
    )
    return {
        "loan_days": int(values["library.loan_days"]),
        "max_loans": int(values["library.max_loans"]),
        "fine_per_day_paise": int(values["library.fine_per_day_paise"]),
    }


# ---- titles and copies ----


def _copy_totals() -> Any:
    """Per title: copies on the shelf (available or issued) and the available ones."""
    return (
        select(
            LibraryCopy.book_id.label("book_id"),
            func.sum(case((LibraryCopy.status == CopyStatus.AVAILABLE, 1), else_=0)).label(
                "available"
            ),
            func.sum(case((LibraryCopy.status.in_(LIVE_COPY), 1), else_=0)).label("total"),
        )
        .group_by(LibraryCopy.book_id)
        .subquery()
    )


def _book_rows() -> Select[Any]:
    totals = _copy_totals()
    return (
        select(
            LibraryBook,
            Branch.name,
            func.coalesce(totals.c.total, 0),
            func.coalesce(totals.c.available, 0),
        )
        .join(Branch, Branch.id == LibraryBook.branch_id)
        .outerjoin(totals, totals.c.book_id == LibraryBook.id)
    )


def _book_out(book: LibraryBook, branch_name: str, total: int, available: int) -> BookOut:
    return BookOut(
        id=book.id,
        branch_id=book.branch_id,
        branch_name=branch_name,
        title=book.title,
        author=book.author,
        isbn=book.isbn,
        category=book.category,
        publisher=book.publisher,
        shelf=book.shelf,
        is_active=book.is_active,
        total_copies=int(total),
        available_copies=int(available),
    )


def _book_filter(
    stmt: AnySelect,
    actor: User,
    *,
    q: str | None,
    category: str | None,
    branch_id: int | None,
) -> AnySelect:
    stmt = scope_library_books(stmt, actor)
    if branch_id is not None:
        stmt = stmt.where(LibraryBook.branch_id == branch_id)
    if category:
        stmt = stmt.where(func.lower(LibraryBook.category) == category.lower())
    if q:
        pattern = _like(q)
        stmt = stmt.where(
            or_(
                LibraryBook.title.ilike(pattern, escape="\\"),
                LibraryBook.author.ilike(pattern, escape="\\"),
                LibraryBook.isbn.ilike(pattern, escape="\\"),
            )
        )
    return stmt


async def list_books(
    db: AsyncSession,
    actor: User,
    *,
    q: str | None,
    category: str | None,
    branch_id: int | None,
    page: int,
    page_size: int,
) -> BookPage:
    total = await db.scalar(
        _book_filter(
            select(func.count(LibraryBook.id)),
            actor,
            q=q,
            category=category,
            branch_id=branch_id,
        )
    )
    rows = await db.execute(
        _book_filter(_book_rows(), actor, q=q, category=category, branch_id=branch_id)
        .order_by(LibraryBook.title, LibraryBook.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return BookPage(
        items=[_book_out(book, name, tot, avail) for book, name, tot, avail in rows.all()],
        total=int(total or 0),
        page=page,
        page_size=page_size,
    )


async def book_detail(db: AsyncSession, actor: User, book_id: int) -> BookDetail:
    row = (
        await db.execute(
            _book_filter(_book_rows(), actor, q=None, category=None, branch_id=None).where(
                LibraryBook.id == book_id
            )
        )
    ).first()
    if row is None:
        raise _not_found("Book")
    book, name, total, available = row
    copies: list[CopyOut] = []
    if actor.role in LIBRARY_MANAGE_ROLES:  # portal users, teachers and accountants see no copies
        rows = await db.scalars(
            scope_library_manage(select(LibraryCopy), LibraryCopy, actor)
            .where(LibraryCopy.book_id == book.id)
            .order_by(LibraryCopy.accession_no, LibraryCopy.id)
        )
        copies = [CopyOut(id=c.id, accession_no=c.accession_no, status=c.status) for c in rows]
    base = _book_out(book, name, total, available).model_dump()
    return BookDetail(**base, copies=copies)


async def _manage_book(db: AsyncSession, actor: User, book_id: int) -> LibraryBook:
    book: LibraryBook | None = await db.scalar(
        scope_library_manage(select(LibraryBook), LibraryBook, actor).where(
            LibraryBook.id == book_id
        )
    )
    if book is None:
        raise _not_found("Book")
    return book


async def _write_branch(db: AsyncSession, actor: User, branch_id: int | None) -> tuple[int, int]:
    """(school, branch) a new title or copy goes to. The owner names the branch; branch staff
    always write to their own branch, and a different branch id is treated as not found."""
    if actor.school_id is None:
        raise _forbidden()
    if actor.role == Role.SCHOOL_OWNER:
        if branch_id is None:
            raise _unprocessable("Choose the branch for this title", "branch_required")
        found = await db.scalar(
            select(Branch.id).where(
                Branch.id == branch_id,
                Branch.school_id == actor.school_id,
                Branch.is_active.is_(True),
            )
        )
        if found is None:
            raise _not_found("Branch")
        return actor.school_id, int(found)
    if actor.branch_id is None:
        raise _forbidden()
    if branch_id is not None and branch_id != actor.branch_id:
        raise _not_found("Branch")
    return actor.school_id, actor.branch_id


async def create_book(db: AsyncSession, actor: User, data: BookIn) -> BookOut:
    school_id, branch_id = await _write_branch(db, actor, data.branch_id)
    numbers = _unique_accessions(data.accession_nos)
    await _ensure_accessions_free(db, branch_id, numbers)
    book = LibraryBook(
        school_id=school_id,
        branch_id=branch_id,
        title=data.title,
        author=data.author or None,
        isbn=data.isbn or None,
        category=data.category or None,
        publisher=data.publisher or None,
        shelf=data.shelf or None,
        is_active=True,
    )
    db.add(book)
    await db.flush()
    db.add_all(
        LibraryCopy(
            school_id=school_id,
            branch_id=branch_id,
            book_id=book.id,
            accession_no=number,
            status=CopyStatus.AVAILABLE,
        )
        for number in numbers
    )
    await _commit_or_conflict(
        db, "An accession number is already used in this branch", "accession_taken"
    )
    detail = await book_detail(db, actor, book.id)
    return BookOut(**detail.model_dump(exclude={"copies"}))


async def update_book(db: AsyncSession, actor: User, book_id: int, data: BookPatch) -> BookDetail:
    book = await _manage_book(db, actor, book_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("is_active") is False and book.is_active:
        open_loans = await db.scalar(
            select(func.count(LibraryLoan.id)).where(
                LibraryLoan.book_id == book.id, LibraryLoan.returned_on.is_(None)
            )
        )
        if open_loans:
            raise _conflict("This title has books out on loan", "book_has_open_loans")
    for key, value in changes.items():
        setattr(book, key, None if value == "" else value)
    await db.commit()
    return await book_detail(db, actor, book.id)


def _new_copies(
    school_id: int, branch_id: int, book_id: int, numbers: list[str]
) -> list[LibraryCopy]:
    return [
        LibraryCopy(
            school_id=school_id,
            branch_id=branch_id,
            book_id=book_id,
            accession_no=number,
            status=CopyStatus.AVAILABLE,
        )
        for number in numbers
    ]


async def add_copies(db: AsyncSession, actor: User, book_id: int, data: CopiesIn) -> BookDetail:
    book = await _manage_book(db, actor, book_id)
    numbers = _unique_accessions(data.accession_nos)
    await _ensure_accessions_free(db, book.branch_id, numbers)
    db.add_all(_new_copies(book.school_id, book.branch_id, book.id, numbers))
    await _commit_or_conflict(
        db, "An accession number is already used in this branch", "accession_taken"
    )
    return await book_detail(db, actor, book.id)


async def set_copy_status(
    db: AsyncSession, actor: User, copy_id: int, data: CopyPatch
) -> BookDetail:
    copy: LibraryCopy | None = await db.scalar(
        scope_library_manage(select(LibraryCopy), LibraryCopy, actor).where(
            LibraryCopy.id == copy_id
        )
    )
    if copy is None:
        raise _not_found("Copy")
    if await _has_open_loan(db, copy.id):
        raise _conflict("This copy is out on loan; return it first", "copy_on_loan")
    copy.status = CopyStatus(data.status)
    await db.commit()
    return await book_detail(db, actor, copy.book_id)


# ---- borrowers ----


async def list_borrowers(
    db: AsyncSession, actor: User, *, book_id: int, q: str
) -> list[BorrowerOut]:
    """Who may borrow this title: active students and active staff of the title's branch."""
    book = await _manage_book(db, actor, book_id)
    pattern = _like(q)
    students = (
        await db.execute(
            select(Student.id, Student.first_name, Student.last_name, Student.admission_no)
            .where(
                Student.school_id == book.school_id,
                Student.branch_id == book.branch_id,
                Student.status == StudentStatus.ACTIVE,
                or_(
                    (Student.first_name + " " + Student.last_name).ilike(pattern, escape="\\"),
                    Student.admission_no.ilike(pattern, escape="\\"),
                ),
            )
            .order_by(Student.first_name, Student.last_name, Student.id)
            .limit(SEARCH_LIMIT)
        )
    ).all()
    staff = (
        await db.execute(
            select(User.id, User.full_name, User.role)
            .where(
                User.school_id == book.school_id,
                User.branch_id == book.branch_id,
                User.role.in_(STAFF_ROLES),
                User.is_active.is_(True),
                User.full_name.ilike(pattern, escape="\\"),
            )
            .order_by(User.full_name, User.id)
            .limit(SEARCH_LIMIT)
        )
    ).all()
    student_counts = dict(
        (
            await db.execute(
                select(LibraryLoan.student_id, func.count(LibraryLoan.id))
                .where(
                    LibraryLoan.student_id.in_([row[0] for row in students]),
                    LibraryLoan.returned_on.is_(None),
                )
                .group_by(LibraryLoan.student_id)
            )
        ).all()
    )
    user_counts = dict(
        (
            await db.execute(
                select(LibraryLoan.user_id, func.count(LibraryLoan.id))
                .where(
                    LibraryLoan.user_id.in_([row[0] for row in staff]),
                    LibraryLoan.returned_on.is_(None),
                )
                .group_by(LibraryLoan.user_id)
            )
        ).all()
    )
    out = [
        BorrowerOut(
            student_id=sid,
            user_id=None,
            name=f"{first} {last}".strip(),
            detail=admission_no,
            open_loans=int(student_counts.get(sid, 0)),
        )
        for sid, first, last, admission_no in students
    ]
    out += [
        BorrowerOut(
            student_id=None,
            user_id=uid,
            name=full_name,
            detail=role.value,
            open_loans=int(user_counts.get(uid, 0)),
        )
        for uid, full_name, role in staff
    ]
    out.sort(key=lambda b: (b.name.casefold(), b.student_id or 0, b.user_id or 0))
    return out[:SEARCH_LIMIT]


# ---- loans: queries ----

_LOAN_COLUMNS = (
    LibraryLoan,
    LibraryBook.title,
    LibraryCopy.accession_no,
    Student.first_name,
    Student.last_name,
    Student.admission_no,
    User.full_name,
    User.role,
)


def _joined(stmt: Any) -> Any:
    """Joins every loan query needs (titles, copies, and the borrower's name for either kind)."""
    return (
        stmt.select_from(LibraryLoan)
        .join(LibraryBook, LibraryBook.id == LibraryLoan.book_id)
        .join(LibraryCopy, LibraryCopy.id == LibraryLoan.copy_id)
        .outerjoin(Student, Student.id == LibraryLoan.student_id)
        .outerjoin(User, User.id == LibraryLoan.user_id)
    )


def _loan_out(row: Any, on: date) -> LoanOut:
    loan, title, accession_no, first, last, admission_no, full_name, role = row
    if loan.student_id is not None:
        borrower_name = f"{first or ''} {last or ''}".strip()
        borrower_detail = admission_no or ""
    else:
        borrower_name = full_name or ""
        borrower_detail = role.value if role is not None else ""
    overdue = 0
    if loan.returned_on is None and loan.due_on < on:
        overdue = (on - loan.due_on).days
    return LoanOut(
        id=loan.id,
        book_id=loan.book_id,
        title=title,
        accession_no=accession_no,
        borrower_name=borrower_name,
        borrower_detail=borrower_detail,
        issued_on=loan.issued_on,
        due_on=loan.due_on,
        returned_on=loan.returned_on,
        outcome=loan.outcome,
        fine_paise=loan.fine_paise,
        fine_paid_on=loan.fine_paid_on,
        overdue_days=overdue,
    )


def _loan_filter(stmt: Any, actor: User, view: LoanView | None, q: str | None, on: date) -> Any:
    stmt = scope_library_manage(stmt, LibraryLoan, actor)
    if view == LoanView.OPEN:
        stmt = stmt.where(LibraryLoan.returned_on.is_(None))
    elif view == LoanView.OVERDUE:
        stmt = stmt.where(LibraryLoan.returned_on.is_(None), LibraryLoan.due_on < on)
    elif view == LoanView.RETURNED:
        stmt = stmt.where(LibraryLoan.returned_on.is_not(None))
    elif view == LoanView.FINES:
        stmt = stmt.where(LibraryLoan.fine_paise > 0, LibraryLoan.fine_paid_on.is_(None))
    if q:
        pattern = _like(q)
        stmt = stmt.where(
            or_(
                LibraryBook.title.ilike(pattern, escape="\\"),
                LibraryCopy.accession_no.ilike(pattern, escape="\\"),
                Student.admission_no.ilike(pattern, escape="\\"),
                (Student.first_name + " " + Student.last_name).ilike(pattern, escape="\\"),
                User.full_name.ilike(pattern, escape="\\"),
            )
        )
    return stmt


async def list_loans(
    db: AsyncSession,
    actor: User,
    *,
    view: LoanView | None,
    q: str | None,
    page: int,
    page_size: int,
) -> LoanPage:
    on = today()
    total = await db.scalar(
        _loan_filter(_joined(select(func.count(LibraryLoan.id))), actor, view, q, on)
    )
    rows = await db.execute(
        _loan_filter(_joined(select(*_LOAN_COLUMNS)), actor, view, q, on)
        .order_by(LibraryLoan.issued_on.desc(), LibraryLoan.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return LoanPage(
        items=[_loan_out(row, on) for row in rows.all()],
        total=int(total or 0),
        page=page,
        page_size=page_size,
    )


async def my_loans(db: AsyncSession, actor: User) -> list[LoanOut]:
    """Loans about the signed-in person: their own (staff), or their own and their children's
    (students and parents). Open loans first, then the newest."""
    on = today()
    rows = await db.execute(
        scope_library_own_loans(_joined(select(*_LOAN_COLUMNS)), actor).order_by(
            LibraryLoan.returned_on.is_(None).desc(),
            LibraryLoan.issued_on.desc(),
            LibraryLoan.id.desc(),
        )
    )
    return [_loan_out(row, on) for row in rows.all()]


async def _loan_out_by_id(db: AsyncSession, loan_id: int, on: date) -> LoanOut:
    row = (
        await db.execute(_joined(select(*_LOAN_COLUMNS)).where(LibraryLoan.id == loan_id))
    ).first()
    if row is None:
        raise _not_found("Loan")
    return _loan_out(row, on)


async def _has_open_loan(db: AsyncSession, copy_id: int) -> bool:
    found = await db.scalar(
        select(LibraryLoan.id)
        .where(LibraryLoan.copy_id == copy_id, LibraryLoan.returned_on.is_(None))
        .limit(1)
    )
    return found is not None


async def _manage_loan(db: AsyncSession, actor: User, loan_id: int) -> LibraryLoan:
    """A loan in the manager's reach, locked for the change (returns and fines)."""
    loan: LibraryLoan | None = await db.scalar(
        scope_library_manage(select(LibraryLoan), LibraryLoan, actor)
        .where(LibraryLoan.id == loan_id)
        .with_for_update()
    )
    if loan is None:
        raise _not_found("Loan")
    return loan


# ---- loans: issue, return, lost, fine paid ----


async def issue_loan(db: AsyncSession, actor: User, data: LoanIn) -> LoanOut:
    """Lend a copy. Checks, in order: copy available, borrower in the title's branch and active,
    the borrower's open-loan limit, and no overdue loan. Loans are issued one at a time per school
    so the limit and the copy state cannot race."""
    if actor.school_id is None:
        raise _forbidden()
    await db.execute(select(School.id).where(School.id == actor.school_id).with_for_update())
    copy: LibraryCopy | None = await db.scalar(
        scope_library_manage(select(LibraryCopy), LibraryCopy, actor).where(
            LibraryCopy.id == data.copy_id
        )
    )
    if copy is None:
        raise _not_found("Copy")
    book = await db.get(LibraryBook, copy.book_id)
    if book is None:
        raise _not_found("Book")
    if not book.is_active:
        raise _conflict("This title is inactive", "book_inactive")
    if copy.status != CopyStatus.AVAILABLE or await _has_open_loan(db, copy.id):
        raise _conflict("This copy is not available", "copy_unavailable")

    rules = await _rules(db, actor.school_id)
    on = today()
    due = data.due_on or on + timedelta(days=rules["loan_days"])
    if due < on:
        raise _unprocessable("due_on cannot be in the past", "due_in_past")

    student_id: int | None = None
    user_id: int | None = None
    if data.student_id is not None:
        student: Student | None = await db.scalar(
            scope_students(select(Student), actor).where(Student.id == data.student_id)
        )
        if student is None:
            raise _not_found("Borrower")
        if student.branch_id != copy.branch_id:
            raise _unprocessable("The borrower is in another branch", "borrower_other_branch")
        if student.status != StudentStatus.ACTIVE:
            raise _unprocessable("The borrower is not an active student", "borrower_not_active")
        student_id = student.id
        borrower = LibraryLoan.student_id == student.id
    else:
        staff: User | None = await db.scalar(
            scope_staff_directory(select(User), actor).where(User.id == data.user_id)
        )
        if staff is None:
            raise _not_found("Borrower")
        if staff.role not in STAFF_ROLES:
            raise _unprocessable("The borrower is not staff", "borrower_not_staff")
        if not staff.is_active:
            raise _unprocessable("The borrower is not active", "borrower_not_active")
        if staff.branch_id != copy.branch_id:
            raise _unprocessable("The borrower is in another branch", "borrower_other_branch")
        user_id = staff.id
        borrower = LibraryLoan.user_id == staff.id

    open_count = await db.scalar(
        select(func.count(LibraryLoan.id)).where(borrower, LibraryLoan.returned_on.is_(None))
    )
    if int(open_count or 0) >= rules["max_loans"]:
        raise _conflict("The borrower already has the most books allowed", "loan_limit")
    overdue = await db.scalar(
        select(LibraryLoan.id)
        .where(borrower, LibraryLoan.returned_on.is_(None), LibraryLoan.due_on < on)
        .limit(1)
    )
    if overdue is not None:
        raise _conflict("The borrower has an overdue book; it must come back first", "has_overdue")

    loan = LibraryLoan(
        school_id=actor.school_id,
        branch_id=copy.branch_id,
        book_id=copy.book_id,
        copy_id=copy.id,
        student_id=student_id,
        user_id=user_id,
        issued_on=on,
        due_on=due,
        fine_paise=0,
        issued_by=actor.id,
    )
    copy.status = CopyStatus.ISSUED
    db.add(loan)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _conflict("This copy was just issued to someone else", "copy_unavailable") from None
    loan_id = loan.id
    await audit.record(
        db,
        actor,
        "library.loan_issued",
        "library_loan",
        loan_id,
        detail={"book_id": book.id},
        school_id=actor.school_id,
        branch_id=copy.branch_id,
    )
    await db.commit()
    return await _loan_out_by_id(db, loan_id, on)


async def return_loan(db: AsyncSession, actor: User, loan_id: int, data: ReturnIn) -> LoanOut:
    """Return a copy, or mark it lost. A late return is fined per day late at the school's rate
    (computed here, never sent by the client). A lost copy is fined the amount given (default 0)."""
    loan = await _manage_loan(db, actor, loan_id)
    if loan.returned_on is not None:
        raise _conflict("This loan is already closed", "loan_closed")
    if data.fine_paise is not None and not data.lost:
        raise _unprocessable("A fine can only be given for a lost book", "fine_requires_lost")
    copy = await db.get(LibraryCopy, loan.copy_id)
    if copy is None:
        raise _not_found("Copy")
    on = today()
    if data.lost:
        loan.outcome = LoanOutcome.LOST
        loan.fine_paise = data.fine_paise or 0
        copy.status = CopyStatus.LOST
        action = "library.loan_lost"
    else:
        rules = await _rules(db, loan.school_id)
        late_days = max(0, (on - loan.due_on).days)
        loan.outcome = LoanOutcome.RETURNED
        loan.fine_paise = late_days * rules["fine_per_day_paise"]
        copy.status = CopyStatus.AVAILABLE
        action = "library.loan_returned"
    loan.returned_on = on
    loan.returned_by = actor.id
    await audit.record(
        db,
        actor,
        action,
        "library_loan",
        loan.id,
        detail={"fine_paise": loan.fine_paise},
        school_id=loan.school_id,
        branch_id=loan.branch_id,
    )
    await db.commit()
    return await _loan_out_by_id(db, loan_id, on)


async def pay_fine(db: AsyncSession, actor: User, loan_id: int) -> LoanOut:
    """Record that a library fine was paid in cash (it is not a school fee and is not invoiced)."""
    loan = await _manage_loan(db, actor, loan_id)
    if loan.fine_paise <= 0:
        raise _conflict("This loan has no fine", "no_fine")
    if loan.fine_paid_on is not None:
        raise _conflict("This fine is already paid", "fine_already_paid")
    on = today()
    loan.fine_paid_on = on
    await audit.record(
        db,
        actor,
        "library.fine_paid",
        "library_loan",
        loan.id,
        detail={"fine_paise": loan.fine_paise},
        school_id=loan.school_id,
        branch_id=loan.branch_id,
    )
    await db.commit()
    return await _loan_out_by_id(db, loan_id, on)


async def get_rules(db: AsyncSession, actor: User) -> RulesOut:
    if actor.school_id is None:
        raise _forbidden()
    return RulesOut(**(await _rules(db, actor.school_id)))


# ---- data export (see app/modules/datarights/export.py) ----


def _export_row(row: Any) -> dict[str, Any]:
    loan, title, accession_no, *_ = row
    return {
        "title": title,
        "accession_no": accession_no,
        "issued_on": loan.issued_on,
        "due_on": loan.due_on,
        "returned_on": loan.returned_on,
        "outcome": loan.outcome.value if loan.outcome is not None else None,
        "fine_paise": loan.fine_paise,
        "fine_paid_on": loan.fine_paid_on,
    }


async def export_own_loans(db: AsyncSession, user: User) -> list[dict[str, Any]] | None:
    """The loans about the signed-in person (None for platform admins, who have no library)."""
    if user.school_id is None or user.role == Role.SUPER_ADMIN:
        return None
    rows = await db.execute(
        scope_library_own_loans(_joined(select(*_LOAN_COLUMNS)), user).order_by(LibraryLoan.id)
    )
    return [_export_row(row) for row in rows.all()]


async def export_student_loans(
    db: AsyncSession, student_id: int, school_id: int
) -> list[dict[str, Any]]:
    rows = await db.execute(
        _joined(select(*_LOAN_COLUMNS))
        .where(LibraryLoan.student_id == student_id, LibraryLoan.school_id == school_id)
        .order_by(LibraryLoan.id)
    )
    return [_export_row(row) for row in rows.all()]
