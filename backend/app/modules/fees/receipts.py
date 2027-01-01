"""Parent UPI and bank receipt uploads. A person with payment rights approves or rejects each one.

Nothing here approves a receipt on its own. Approval records a normal Payment through
`service.record_payment`, in the same transaction that flips the submission to `approved`.
"""

import asyncio
import hashlib
import io
import re
import warnings
from datetime import date
from typing import Any, cast

from fastapi import HTTPException, status
from fastapi.concurrency import run_in_threadpool
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.tenant import scope_receipt_submissions, scope_students
from app.db.base import utcnow
from app.modules.audit import service as audit
from app.modules.fees.models import (
    FeeReceiptStatus,
    FeeReceiptSubmission,
    Invoice,
    Payment,
    PaymentMethod,
    PaymentStatus,
)
from app.modules.fees.receipt_schemas import (
    ReceiptInfo,
    ReceiptSubmissionOut,
    ReceiptSubmissionPage,
)
from app.modules.fees.schemas import PaymentCreate
from app.modules.fees.service import record_payment, reference_already_paid, today
from app.modules.settings import service as settings_service
from app.modules.students.models import Student
from app.modules.users.models import User

MAX_RECEIPT_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_PIXELS = 12_000_000
MAX_RECEIPT_SIDE = 2000
MAX_PENDING_PER_INVOICE = 3

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC = b"\xff\xd8\xff"
_UTR_SPACES = re.compile(r"\s+")
_UTR_VALID = re.compile(r"[A-Z0-9]{8,35}")
# Decoding an image is memory-hungry and the server is small: nobody queues for a slot.
_IMAGE_SLOTS = asyncio.Semaphore(2)


def _family_school(actor: User) -> int:
    if actor.school_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Not allowed")
    return actor.school_id


def _invalid_image() -> ApiError:
    return ApiError(422, "Upload a PNG or JPEG image", "invalid_image")


# ---- validation helpers ----


def normalise_utr(value: str) -> str:
    """Spaces removed and upper-cased. Bank and UPI UTRs are letters and digits only."""
    cleaned = _UTR_SPACES.sub("", value).upper()
    if not _UTR_VALID.fullmatch(cleaned):
        raise ApiError(422, "The UTR number must be 8 to 35 letters or digits", "invalid_utr")
    return cleaned


def normalise_receipt_image(raw: bytes) -> tuple[bytes, str]:
    """Check the real file type (magic bytes, not the client's claim), decode it and re-encode it
    as a JPEG no larger than MAX_RECEIPT_SIDE on either side.

    Re-encoding drops all metadata (EXIF, GPS, text chunks) and keeps only the pixels. Returns the
    new bytes and their content type.
    """
    if not raw:
        raise ApiError(422, "The file is empty", "invalid_image")
    if len(raw) > MAX_RECEIPT_BYTES:
        raise ApiError(413, "The file is larger than 2 MB", "file_too_large")
    if raw.startswith(_PNG_MAGIC):
        kind = "PNG"
    elif raw.startswith(_JPEG_MAGIC):
        kind = "JPEG"
    else:
        raise _invalid_image()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            probe = Image.open(io.BytesIO(raw), formats=[kind])
            width, height = probe.size
            if width < 1 or height < 1:
                raise _invalid_image()
            if width * height > MAX_RECEIPT_PIXELS:
                raise ApiError(422, "The image has too many pixels", "image_too_large")
            probe.verify()
            frame = Image.open(io.BytesIO(raw), formats=[kind])
            frame.load()
            upright = ImageOps.exif_transpose(frame)
            flat = upright.convert("RGB")
            flat.thumbnail((MAX_RECEIPT_SIDE, MAX_RECEIPT_SIDE))
            out = io.BytesIO()
            flat.save(out, format="JPEG", quality=85)
            if out.tell() > MAX_RECEIPT_BYTES:
                raise ApiError(413, "The image is too large", "file_too_large")
            return out.getvalue(), "image/jpeg"
    except ApiError:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        SyntaxError,
        ValueError,
        EOFError,
    ):
        raise _invalid_image() from None


async def _check_utr_not_paid(
    db: AsyncSession, school_id: int, utr: str, *, excluding: int | None = None
) -> None:
    """Raise 409 when a received payment (for example one the office typed in) has this UTR."""
    if await reference_already_paid(db, school_id, utr, excluding=excluding):
        raise ApiError(409, "A payment with this UTR number is already recorded", "duplicate_utr")


async def _check_duplicates(db: AsyncSession, school_id: int, utr: str, digest: str) -> None:
    """Raise 409 when this UTR is already paid, or an open (not rejected) submission already has
    this UTR or this image."""
    await _check_utr_not_paid(db, school_id, utr)
    open_ = FeeReceiptSubmission.status != FeeReceiptStatus.REJECTED
    same_utr = await db.scalar(
        select(FeeReceiptSubmission.id)
        .where(
            FeeReceiptSubmission.school_id == school_id,
            FeeReceiptSubmission.utr_number == utr,
            open_,
        )
        .limit(1)
    )
    if same_utr is not None:
        raise ApiError(409, "This UTR number has already been submitted", "duplicate_utr")
    same_image = await db.scalar(
        select(FeeReceiptSubmission.id)
        .where(
            FeeReceiptSubmission.school_id == school_id,
            FeeReceiptSubmission.image_sha256 == digest,
            open_,
        )
        .limit(1)
    )
    if same_image is not None:
        raise ApiError(409, "This receipt image has already been submitted", "duplicate_receipt")


# ---- output ----


async def _rows_out(
    db: AsyncSession,
    conditions: list[Any],
    *,
    limit: int | None = None,
    offset: int = 0,
) -> list[ReceiptSubmissionOut]:
    """Submissions with invoice, student and the invoice's current balance (one query).

    Callers apply visibility first. This function never reads the acting user, so it is safe
    after a commit.
    """
    received = (
        select(func.coalesce(func.sum(Payment.amount_paise), 0))
        .where(Payment.invoice_id == Invoice.id, Payment.status == PaymentStatus.RECEIVED)
        .correlate(Invoice)
        .scalar_subquery()
    )
    balance = (
        Invoice.gross_paise - Invoice.discount_paise - Invoice.carried_forward_paise - received
    )
    stmt = (
        select(
            FeeReceiptSubmission,
            Invoice.invoice_no,
            Invoice.title,
            Student.first_name,
            Student.last_name,
            balance,
        )
        .join(Invoice, Invoice.id == FeeReceiptSubmission.invoice_id)
        .join(Student, Student.id == FeeReceiptSubmission.student_id)
        .where(*conditions)
        .order_by(FeeReceiptSubmission.id.desc())
    )
    if limit is not None:
        stmt = stmt.limit(limit).offset(offset)
    out: list[ReceiptSubmissionOut] = []
    for sub, inv_no, title, first, last, bal in (await db.execute(stmt)).all():
        out.append(
            ReceiptSubmissionOut(
                id=sub.id,
                invoice_id=sub.invoice_id,
                invoice_no=inv_no,
                invoice_title=title,
                student_id=sub.student_id,
                student_name=f"{first} {last}".strip(),
                amount_paise=sub.amount_paise,
                balance_paise=int(bal),
                utr_number=sub.utr_number,
                paid_on=sub.paid_on,
                status=sub.status,
                rejection_reason=sub.rejection_reason,
                created_at=sub.created_at,
                reviewed_at=sub.reviewed_at,
                payment_id=sub.payment_id,
            )
        )
    return out


# ---- parent and student side ----


async def info(db: AsyncSession, actor: User) -> ReceiptInfo:
    school_id = _family_school(actor)
    enabled = await settings_service.get_bool(
        db, "fees.receipt_upload_enabled", school_id=school_id
    )
    upi_id = await settings_service.get_str(db, "fees.upi_id", school_id=school_id)
    payee = await settings_service.get_str(db, "fees.upi_payee_name", school_id=school_id)
    return ReceiptInfo(enabled=enabled, upi_id=upi_id or None, payee_name=payee or None)


async def submit(
    db: AsyncSession,
    actor: User,
    *,
    invoice_id: int,
    amount_paise: int,
    utr_number: str,
    paid_on: date,
    data: bytes,
) -> ReceiptSubmissionOut:
    await settings_service.require_family_portal(db, actor, "portal.parent_sees_fees")
    school_id = _family_school(actor)
    if not await settings_service.get_bool(
        db, "fees.receipt_upload_enabled", school_id=school_id
    ):
        raise ApiError(
            403, "Receipt upload is not turned on by the school", "receipt_upload_disabled"
        )
    utr = normalise_utr(utr_number)
    if amount_paise <= 0:
        raise ApiError(422, "Amount must be more than zero", "invalid_amount")
    if paid_on > today():
        raise ApiError(422, "Payment date cannot be in the future", "future_date")
    # Own children only: the invoice must belong to a student this login may see.
    inv = await db.scalar(
        scope_students(select(Invoice).join(Student, Student.id == Invoice.student_id), actor)
        .where(Invoice.id == invoice_id)
    )
    if inv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    await _check_utr_not_paid(db, school_id, utr)
    # No transaction (and so no lock or connection) is held while the image is decoded.
    await db.commit()
    if _IMAGE_SLOTS.locked():
        raise ApiError(429, "The server is busy, try again in a moment", "busy")
    async with _IMAGE_SLOTS:
        image, content_type = await run_in_threadpool(normalise_receipt_image, data)
    digest = hashlib.sha256(image).hexdigest()
    # Same row lock that payments take, so two uploads or a payment and an upload cannot race.
    await db.execute(update(Invoice).where(Invoice.id == inv.id).values(updated_at=utcnow()))
    await db.refresh(inv)
    if inv.status_cancelled:
        raise ApiError(409, "This invoice is cancelled", "invoice_cancelled")
    received = int(
        await db.scalar(
            select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
                Payment.invoice_id == inv.id, Payment.status == PaymentStatus.RECEIVED
            )
        )
        or 0
    )
    balance = inv.gross_paise - inv.discount_paise - inv.carried_forward_paise - received
    if balance <= 0:
        raise ApiError(409, "Nothing is due on this invoice", "nothing_due")
    if amount_paise > balance:
        raise ApiError(422, "The amount is more than the balance due", "amount_exceeds_balance")
    waiting = await db.scalar(
        select(func.count())
        .select_from(FeeReceiptSubmission)
        .where(
            FeeReceiptSubmission.invoice_id == inv.id,
            FeeReceiptSubmission.status == FeeReceiptStatus.PENDING,
        )
    )
    if (waiting or 0) >= MAX_PENDING_PER_INVOICE:
        raise ApiError(
            409,
            "Receipts for this invoice are already waiting for review",
            "too_many_pending",
        )
    await _check_duplicates(db, school_id, utr, digest)

    branch_id = inv.branch_id
    student_id = inv.student_id
    row = FeeReceiptSubmission(
        school_id=school_id,
        branch_id=branch_id,
        student_id=student_id,
        invoice_id=inv.id,
        submitted_by=actor.id,
        image=image,
        content_type=content_type,
        image_sha256=digest,
        amount_paise=amount_paise,
        utr_number=utr,
        paid_on=paid_on,
        status=FeeReceiptStatus.PENDING,
        created_at=utcnow(),
    )
    db.add(row)
    try:
        await db.flush()
    except IntegrityError:
        # A concurrent upload with the same UTR or image won the race.
        await db.rollback()
        await _check_duplicates(db, school_id, utr, digest)
        raise ApiError(409, "Could not save the receipt, please try again", "try_again") from None
    sid = row.id
    await audit.record(
        db, actor, "fee.receipt_submitted", "receipt_submission", sid,
        detail={"amount_paise": amount_paise},
        school_id=school_id, branch_id=branch_id,
    )
    out = (await _rows_out(db, [FeeReceiptSubmission.id == sid]))[0]
    await db.commit()
    return out


# ---- listing and images (family and fee staff) ----


async def list_submissions(
    db: AsyncSession,
    actor: User,
    *,
    status_filter: FeeReceiptStatus | None,
    page: int,
    page_size: int,
) -> ReceiptSubmissionPage:
    await settings_service.require_family_portal(db, actor, "portal.parent_sees_fees")
    cond: list[Any] = []
    if status_filter is not None:
        cond.append(FeeReceiptSubmission.status == status_filter)
    total = await db.scalar(
        scope_receipt_submissions(
            select(func.count()).select_from(FeeReceiptSubmission), actor
        ).where(*cond)
    )
    visible = scope_receipt_submissions(select(FeeReceiptSubmission.id), actor).where(*cond)
    items = await _rows_out(
        db,
        [FeeReceiptSubmission.id.in_(visible.order_by(None))],
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return ReceiptSubmissionPage(
        items=items, total=int(total or 0), page=page, page_size=page_size
    )


async def image(db: AsyncSession, actor: User, submission_id: int) -> tuple[bytes, str]:
    await settings_service.require_family_portal(db, actor, "portal.parent_sees_fees")
    found = (
        await db.execute(
            scope_receipt_submissions(
                select(FeeReceiptSubmission.image, FeeReceiptSubmission.content_type), actor
            ).where(FeeReceiptSubmission.id == submission_id)
        )
    ).one_or_none()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Receipt submission not found")
    return found[0], found[1]


# ---- staff review ----


async def _reviewable(db: AsyncSession, actor: User, submission_id: int) -> FeeReceiptSubmission:
    sub: FeeReceiptSubmission | None = await db.scalar(
        scope_receipt_submissions(select(FeeReceiptSubmission), actor).where(
            FeeReceiptSubmission.id == submission_id
        )
    )
    if sub is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Receipt submission not found")
    return sub


async def approve(db: AsyncSession, actor: User, submission_id: int) -> ReceiptSubmissionOut:
    sub = await _reviewable(db, actor, submission_id)
    if sub.status != FeeReceiptStatus.PENDING:
        raise ApiError(409, "This receipt has already been reviewed", "already_reviewed")
    sid = sub.id
    school_id = sub.school_id
    branch_id = sub.branch_id
    invoice_id = sub.invoice_id
    utr = sub.utr_number
    await _check_utr_not_paid(db, school_id, utr)
    payment_in = PaymentCreate(
        amount_paise=sub.amount_paise,
        method=PaymentMethod.UPI,
        reference=sub.utr_number,
        paid_on=sub.paid_on,
    )

    async def flip(payment_id: int) -> None:
        # Runs inside record_payment's transaction. Only one caller can move pending -> approved.
        await _check_utr_not_paid(db, school_id, utr, excluding=payment_id)
        result = cast(
            CursorResult[Any],
            await db.execute(
                update(FeeReceiptSubmission)
                .where(
                    FeeReceiptSubmission.id == sid,
                    FeeReceiptSubmission.status == FeeReceiptStatus.PENDING,
                )
                .values(
                    status=FeeReceiptStatus.APPROVED,
                    payment_id=payment_id,
                    reviewed_by=actor.id,
                    reviewed_at=utcnow(),
                )
            ),
        )
        if result.rowcount != 1:
            raise ApiError(409, "This receipt has already been reviewed", "already_reviewed")
        await audit.record(
            db, actor, "fee.receipt_approved", "receipt_submission", sid,
            detail={"payment_id": payment_id},
            school_id=school_id, branch_id=branch_id,
        )

    await record_payment(db, actor, invoice_id, payment_in, before_commit=flip)
    return (await _rows_out(db, [FeeReceiptSubmission.id == sid]))[0]


async def reject(
    db: AsyncSession, actor: User, submission_id: int, reason: str
) -> ReceiptSubmissionOut:
    sub = await _reviewable(db, actor, submission_id)
    if sub.status != FeeReceiptStatus.PENDING:
        raise ApiError(409, "This receipt has already been reviewed", "already_reviewed")
    sid = sub.id
    school_id = sub.school_id
    branch_id = sub.branch_id
    result = cast(
        CursorResult[Any],
        await db.execute(
            update(FeeReceiptSubmission)
            .where(
                FeeReceiptSubmission.id == sid,
                FeeReceiptSubmission.status == FeeReceiptStatus.PENDING,
            )
            .values(
                status=FeeReceiptStatus.REJECTED,
                rejection_reason=reason,
                reviewed_by=actor.id,
                reviewed_at=utcnow(),
            )
        ),
    )
    if result.rowcount != 1:
        await db.rollback()
        raise ApiError(409, "This receipt has already been reviewed", "already_reviewed")
    await audit.record(
        db, actor, "fee.receipt_rejected", "receipt_submission", sid,
        school_id=school_id, branch_id=branch_id,
    )
    await db.commit()
    return (await _rows_out(db, [FeeReceiptSubmission.id == sid]))[0]
