from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.modules.fees.models import FeeReceiptStatus
from app.modules.fees.schemas import Reason


class ReceiptInfo(BaseModel):
    """What a parent needs to pay by UPI before uploading the receipt."""

    enabled: bool
    upi_id: str | None
    payee_name: str | None


class ReceiptSubmissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    invoice_no: str
    invoice_title: str
    student_id: int
    student_name: str
    amount_paise: int
    balance_paise: int
    utr_number: str
    paid_on: date
    status: FeeReceiptStatus
    rejection_reason: str | None
    created_at: datetime
    reviewed_at: datetime | None
    payment_id: int | None


class ReceiptSubmissionPage(BaseModel):
    items: list[ReceiptSubmissionOut]
    total: int
    page: int
    page_size: int


class ReceiptReject(BaseModel):
    reason: Reason
