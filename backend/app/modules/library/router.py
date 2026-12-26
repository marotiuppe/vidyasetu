"""Library endpoints. Scope comes from the token; ids in paths and bodies are checked against it in
the service (outside the reach of the caller: 404). Super admins get 403 on every route.

`/books` (GET, POST), `/loans/mine` and `/rules` are declared before their `/{id}` siblings so
they are never read as an id.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.core.deps import CurrentUser, DbSession, require_roles
from app.core.tenant import LIBRARY_MANAGE_ROLES, LIBRARY_READ_ROLES
from app.modules.library import service
from app.modules.library.schemas import (
    BookDetail,
    BookIn,
    BookOut,
    BookPage,
    BookPatch,
    BorrowerOut,
    CopiesIn,
    CopyPatch,
    LoanIn,
    LoanOut,
    LoanPage,
    ReturnIn,
    RulesOut,
)
from app.modules.library.service import LoanView
from app.modules.settings.deps import require_feature
from app.modules.users.models import Role

router = APIRouter(
    prefix="/library",
    tags=["library"],
    dependencies=[Depends(require_feature("extras"))],
)

_managers = Depends(require_roles(*LIBRARY_MANAGE_ROLES))
_readers = Depends(require_roles(*LIBRARY_READ_ROLES))
_with_login = Depends(require_roles(*(role for role in Role if role != Role.SUPER_ADMIN)))

Id = Annotated[int, Path(ge=1)]
OptionalId = Annotated[int | None, Query(ge=1)]
Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]
SearchText = Annotated[str | None, Query(max_length=100)]


@router.get("/books", response_model=BookPage, dependencies=[_readers])
async def list_books(
    db: DbSession,
    actor: CurrentUser,
    q: SearchText = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    branch_id: OptionalId = None,
    page: Page = 1,
    page_size: PageSize = 25,
) -> BookPage:
    return await service.list_books(
        db,
        actor,
        q=q,
        category=category,
        branch_id=branch_id,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/books",
    response_model=BookOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_managers],
)
async def create_book(data: BookIn, db: DbSession, actor: CurrentUser) -> BookOut:
    return await service.create_book(db, actor, data)


@router.get("/books/{book_id}", response_model=BookDetail, dependencies=[_readers])
async def get_book(book_id: Id, db: DbSession, actor: CurrentUser) -> BookDetail:
    return await service.book_detail(db, actor, book_id)


@router.patch("/books/{book_id}", response_model=BookDetail, dependencies=[_managers])
async def update_book(
    book_id: Id, data: BookPatch, db: DbSession, actor: CurrentUser
) -> BookDetail:
    return await service.update_book(db, actor, book_id, data)


@router.post("/books/{book_id}/copies", response_model=BookDetail, dependencies=[_managers])
async def add_copies(
    book_id: Id, data: CopiesIn, db: DbSession, actor: CurrentUser
) -> BookDetail:
    return await service.add_copies(db, actor, book_id, data)


@router.patch("/copies/{copy_id}", response_model=BookDetail, dependencies=[_managers])
async def set_copy_status(
    copy_id: Id, data: CopyPatch, db: DbSession, actor: CurrentUser
) -> BookDetail:
    return await service.set_copy_status(db, actor, copy_id, data)


@router.get("/borrowers", response_model=list[BorrowerOut], dependencies=[_managers])
async def list_borrowers(
    db: DbSession,
    actor: CurrentUser,
    book_id: Annotated[int, Query(ge=1)],
    q: Annotated[str, Query(min_length=2, max_length=100)],
) -> list[BorrowerOut]:
    return await service.list_borrowers(db, actor, book_id=book_id, q=q)


@router.get("/loans", response_model=LoanPage, dependencies=[_managers])
async def list_loans(
    db: DbSession,
    actor: CurrentUser,
    view: Annotated[LoanView | None, Query(alias="status")] = None,
    q: SearchText = None,
    page: Page = 1,
    page_size: PageSize = 25,
) -> LoanPage:
    return await service.list_loans(
        db, actor, view=view, q=q, page=page, page_size=page_size
    )


@router.get("/loans/mine", response_model=list[LoanOut], dependencies=[_with_login])
async def my_loans(db: DbSession, actor: CurrentUser) -> list[LoanOut]:
    return await service.my_loans(db, actor)


@router.post(
    "/loans",
    response_model=LoanOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_managers],
)
async def issue_loan(data: LoanIn, db: DbSession, actor: CurrentUser) -> LoanOut:
    return await service.issue_loan(db, actor, data)


@router.post("/loans/{loan_id}/return", response_model=LoanOut, dependencies=[_managers])
async def return_loan(
    loan_id: Id, data: ReturnIn, db: DbSession, actor: CurrentUser
) -> LoanOut:
    return await service.return_loan(db, actor, loan_id, data)


@router.post("/loans/{loan_id}/fine-paid", response_model=LoanOut, dependencies=[_managers])
async def pay_fine(loan_id: Id, db: DbSession, actor: CurrentUser) -> LoanOut:
    return await service.pay_fine(db, actor, loan_id)


@router.get("/rules", response_model=RulesOut, dependencies=[_readers])
async def get_rules(db: DbSession, actor: CurrentUser) -> RulesOut:
    return await service.get_rules(db, actor)
