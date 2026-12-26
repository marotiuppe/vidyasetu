"""Request and response schemas for the library. Money is integer paise. Borrower names are only
ever returned to managers (borrowers, loan lists) or to the borrower's own family or self."""

from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.library.models import CopyStatus, LoanOutcome

MAX_FINE_PAISE = 100_000_000  # Rs 10 lakh: a sanity bound for one fine

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Author = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None
Isbn = (
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=20, pattern=r"^[0-9Xx-]+$")]
    | None
)
Category = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None
Publisher = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None
Shelf = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] | None
Accession = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Fine = Annotated[int, Field(ge=0, le=MAX_FINE_PAISE)] | None


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BookIn(_In):
    """A new title with its first copies. `branch_id` is required for the school owner and
    ignored for branch staff (their own branch is used)."""

    title: Title
    author: Author = None
    isbn: Isbn = None
    category: Category = None
    publisher: Publisher = None
    shelf: Shelf = None
    branch_id: int | None = Field(default=None, ge=1)
    accession_nos: list[Accession] = Field(default_factory=list, max_length=200)


class BookPatch(_In):
    """Edit a title. Only the fields sent change; title and is_active cannot be cleared."""

    title: Title | None = None
    author: Author = None
    isbn: Isbn = None
    category: Category = None
    publisher: Publisher = None
    shelf: Shelf = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _not_cleared(self) -> Self:
        for key in ("title", "is_active"):
            if key in self.model_fields_set and getattr(self, key) is None:
                raise ValueError(f"{key} cannot be empty")
        return self


class CopiesIn(_In):
    accession_nos: list[Accession] = Field(min_length=1, max_length=200)


class CopyPatch(_In):
    """Change a copy's state. Issued copies change only by issuing or returning a loan."""

    status: CopyStatus = Field(..., description="available, withdrawn or lost")

    @model_validator(mode="after")
    def _not_issued(self) -> Self:
        if self.status == CopyStatus.ISSUED:
            raise ValueError("status must be available, withdrawn or lost")
        return self


class LoanIn(_In):
    """Lend a copy to exactly one borrower: a student (`student_id`) or a staff member
    (`user_id`) of the copy's branch. `due_on` defaults to the loan period from today."""

    copy_id: int = Field(ge=1)
    student_id: int | None = Field(default=None, ge=1)
    user_id: int | None = Field(default=None, ge=1)
    due_on: date | None = None

    @model_validator(mode="after")
    def _one_borrower(self) -> Self:
        if (self.student_id is None) == (self.user_id is None):
            raise ValueError("give exactly one of student_id or user_id")
        return self


class ReturnIn(_In):
    """Return a loan. `lost: true` marks the copy lost instead; then `fine_paise` is the fine
    charged (default 0). `fine_paise` is refused for a normal return (the fine is computed)."""

    lost: bool = False
    fine_paise: Fine = None


class BookOut(BaseModel):
    id: int
    branch_id: int
    branch_name: str
    title: str
    author: str | None
    isbn: str | None
    category: str | None
    publisher: str | None
    shelf: str | None
    is_active: bool
    total_copies: int
    available_copies: int


class CopyOut(BaseModel):
    id: int
    accession_no: str
    status: CopyStatus


class BookDetail(BookOut):
    """A title with its copies. `copies` is empty for everyone but library managers."""

    copies: list[CopyOut]


class BookPage(BaseModel):
    items: list[BookOut]
    total: int
    page: int
    page_size: int


class BorrowerOut(BaseModel):
    student_id: int | None
    user_id: int | None
    name: str
    detail: str
    open_loans: int


class LoanOut(BaseModel):
    id: int
    book_id: int
    title: str
    accession_no: str
    borrower_name: str
    borrower_detail: str
    issued_on: date
    due_on: date
    returned_on: date | None
    outcome: LoanOutcome | None
    fine_paise: int
    fine_paid_on: date | None
    overdue_days: int


class LoanPage(BaseModel):
    items: list[LoanOut]
    total: int
    page: int
    page_size: int


class RulesOut(BaseModel):
    loan_days: int
    max_loans: int
    fine_per_day_paise: int
