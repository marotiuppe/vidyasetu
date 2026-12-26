"""Request and response schemas for student certificates. Money is integer paise; nothing here
carries government identifiers other than the PEN, which only transfer and leaving certificates
print."""

from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.certificates.models import CertificateStatus, CertificateType

Purpose = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None
Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None
Conduct = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None
Remarks = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None
CancelReason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CertificateIn(_In):
    """Issue one certificate. Leaving fields apply to transfer and leaving only (ignored for
    bonafide). `mark_left` (default true) moves an active student to transferred or left."""

    student_id: int = Field(ge=1)
    type: CertificateType
    issued_on: date
    purpose: Purpose = None
    leaving_date: date | None = None
    reason: Reason = None
    conduct: Conduct = None
    remarks: Remarks = None
    mark_left: bool = True
    allow_dues: bool = False

    @model_validator(mode="after")
    def _required_by_type(self) -> Self:
        if self.type == CertificateType.BONAFIDE:
            if not (self.purpose or "").strip():
                raise ValueError("purpose is required for a bonafide certificate")
            return self
        if self.leaving_date is None:
            raise ValueError("leaving_date is required for a transfer or leaving certificate")
        if not (self.reason or "").strip():
            raise ValueError("reason is required for a transfer or leaving certificate")
        return self


class CertificateCancelIn(_In):
    reason: CancelReason


class CertificateOut(BaseModel):
    id: int
    type: CertificateType
    serial_no: str
    student_id: int
    student_name: str
    admission_no: str
    class_label: str | None
    branch_name: str
    issued_on: date
    purpose: str | None
    leaving_date: date | None
    reason: str | None
    conduct: str | None
    remarks: str | None
    status: CertificateStatus
    cancel_reason: str | None


class CertificatePage(BaseModel):
    items: list[CertificateOut]
    total: int
    page: int
    page_size: int


class PrefillOut(BaseModel):
    """What the issue form needs about a student. `dues_paise` is null when the viewer may not
    see fees (clerks) or the fees module is off; `existing_serial` is the student's latest issued
    certificate of the requested type within the viewer's reach."""

    student_id: int
    student_name: str
    admission_no: str
    class_label: str | None
    admission_date: date
    date_of_birth: date
    is_active: bool
    dues_paise: int | None
    existing_serial: str | None
