from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from app.core.deps import CurrentUser, DbSession, require_roles
from app.modules.fees import receipts
from app.modules.fees.models import FeeReceiptStatus
from app.modules.fees.receipt_schemas import (
    ReceiptInfo,
    ReceiptReject,
    ReceiptSubmissionOut,
    ReceiptSubmissionPage,
)
from app.modules.fees.receipts import MAX_RECEIPT_BYTES
from app.modules.fees.schemas import MAX_PAISE
from app.modules.settings.deps import require_feature
from app.modules.users.models import Role

router = APIRouter(tags=["fees"], dependencies=[Depends(require_feature("fees"))])

# Who records payments: their branch (school owner: the whole school).
_PAYERS = (Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.ACCOUNTANT, Role.CLERK)
_payers = Depends(require_roles(*_PAYERS))
# Families see only uploads for their own children (scoped in the service).
_family = Depends(require_roles(Role.PARENT, Role.STUDENT))
_viewers = Depends(require_roles(*_PAYERS, Role.PARENT, Role.STUDENT))

Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@router.get("/fees/receipt-submissions/info", response_model=ReceiptInfo, dependencies=[_family])
async def receipt_info(db: DbSession, actor: CurrentUser) -> ReceiptInfo:
    return await receipts.info(db, actor)


@router.post(
    "/fees/receipt-submissions",
    response_model=ReceiptSubmissionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_family],
)
async def submit_receipt(
    db: DbSession,
    actor: CurrentUser,
    invoice_id: Annotated[int, Form(gt=0)],
    amount_paise: Annotated[int, Form(gt=0, le=MAX_PAISE)],
    utr_number: Annotated[str, Form(min_length=8, max_length=60)],
    paid_on: Annotated[date, Form()],
    file: Annotated[UploadFile, File()],
) -> ReceiptSubmissionOut:
    # One byte past the limit is enough to detect an oversized file without reading it all.
    data = await file.read(MAX_RECEIPT_BYTES + 1)
    return await receipts.submit(
        db,
        actor,
        invoice_id=invoice_id,
        amount_paise=amount_paise,
        utr_number=utr_number,
        paid_on=paid_on,
        data=data,
    )


@router.get(
    "/fees/receipt-submissions",
    response_model=ReceiptSubmissionPage,
    dependencies=[_viewers],
)
async def list_receipts(
    db: DbSession,
    actor: CurrentUser,
    status_filter: Annotated[FeeReceiptStatus | None, Query(alias="status")] = None,
    page: Page = 1,
    page_size: PageSize = 20,
) -> ReceiptSubmissionPage:
    return await receipts.list_submissions(
        db, actor, status_filter=status_filter, page=page, page_size=page_size
    )


@router.get("/fees/receipt-submissions/{submission_id}/image", dependencies=[_viewers])
async def receipt_image(submission_id: int, db: DbSession, actor: CurrentUser) -> Response:
    data, content_type = await receipts.image(db, actor, submission_id)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post(
    "/fees/receipt-submissions/{submission_id}/approve",
    response_model=ReceiptSubmissionOut,
    dependencies=[_payers],
)
async def approve_receipt(
    submission_id: int, db: DbSession, actor: CurrentUser
) -> ReceiptSubmissionOut:
    return await receipts.approve(db, actor, submission_id)


@router.post(
    "/fees/receipt-submissions/{submission_id}/reject",
    response_model=ReceiptSubmissionOut,
    dependencies=[_payers],
)
async def reject_receipt(
    submission_id: int, data: ReceiptReject, db: DbSession, actor: CurrentUser
) -> ReceiptSubmissionOut:
    return await receipts.reject(db, actor, submission_id, data.reason)
