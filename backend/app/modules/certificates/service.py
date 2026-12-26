"""Student certificates: issue (bonafide, transfer, leaving), list, prefill, PDF data and cancel.

Scope comes from the token: students through `scope_students`, certificates through
`scope_certificates` (a certificate keeps the branch it was issued in). Dues use the fees
module's rule. Every issue and cancel is audited with the type and serial only.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.tenant import (
    CERTIFICATE_LEAVING_ROLES,
    CERTIFICATE_ROLES,
    AnySelect,
    scope_certificates,
    scope_students,
)
from app.db.base import as_utc, utcnow
from app.modules.academics.models import AcademicYear, SchoolClass, Section
from app.modules.audit import service as audit
from app.modules.branches.models import Branch
from app.modules.certificates.models import Certificate, CertificateStatus, CertificateType
from app.modules.certificates.schemas import (
    CertificateCancelIn,
    CertificateIn,
    CertificateOut,
    CertificatePage,
    PrefillOut,
)
from app.modules.fees import service as fees_service
from app.modules.schools.models import School, SchoolLogo
from app.modules.settings import service as settings_service
from app.modules.students.models import Enrollment, Guardian, Student, StudentStatus
from app.modules.users.models import Role, User

IST = timezone(timedelta(hours=5, minutes=30))  # no DST, so a fixed offset is exact
SERIAL_CODE: dict[CertificateType, str] = {
    CertificateType.BONAFIDE: "BC",
    CertificateType.TRANSFER: "TC",
    CertificateType.LEAVING: "LC",
}
LEAVING_TYPES = (CertificateType.TRANSFER, CertificateType.LEAVING)
# The student status a transfer or leaving certificate sets (only when the student was active).
STATUS_SET_BY: dict[CertificateType, StudentStatus] = {
    CertificateType.TRANSFER: StudentStatus.TRANSFERRED,
    CertificateType.LEAVING: StudentStatus.LEFT,
}
GUARDIAN_KEYS = ("father", "mother", "guardian")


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


def _out(cert: Certificate) -> CertificateOut:
    snap = cert.data
    return CertificateOut(
        id=cert.id,
        type=cert.type,
        serial_no=cert.serial_no,
        student_id=cert.student_id,
        student_name=str(snap.get("student_name") or ""),
        admission_no=str(snap.get("admission_no") or ""),
        class_label=snap.get("class_label"),
        branch_name=str(snap.get("branch_name") or ""),
        issued_on=cert.issued_on,
        purpose=cert.purpose,
        leaving_date=cert.leaving_date,
        reason=cert.reason,
        conduct=cert.conduct,
        remarks=cert.remarks,
        status=cert.status,
        cancel_reason=cert.cancel_reason,
    )


# ---- lookups ----


async def _student_in_reach(db: AsyncSession, actor: User, student_id: int) -> Student:
    student: Student | None = await db.scalar(
        scope_students(select(Student), actor).where(Student.id == student_id)
    )
    if student is None:
        raise _not_found("Student")
    return student


async def _load(db: AsyncSession, actor: User, cert_id: int, *, lock: bool = False) -> Certificate:
    stmt = scope_certificates(select(Certificate), actor).where(Certificate.id == cert_id)
    if lock:
        stmt = stmt.with_for_update()
    cert: Certificate | None = await db.scalar(stmt)
    if cert is None:
        raise _not_found("Certificate")
    return cert


async def _current_year(db: AsyncSession, school_id: int) -> AcademicYear | None:
    return await db.scalar(
        select(AcademicYear).where(
            AcademicYear.school_id == school_id, AcademicYear.is_current.is_(True)
        )
    )


async def _placement(db: AsyncSession, student_id: int) -> tuple[str | None, str | None]:
    """Class and section label and academic-year name of the student's placement: the current
    year if there is one, else the latest year they were enrolled in."""
    row = (
        await db.execute(
            select(SchoolClass.name, Section.name, AcademicYear.name)
            .select_from(Enrollment)
            .join(AcademicYear, AcademicYear.id == Enrollment.academic_year_id)
            .join(SchoolClass, SchoolClass.id == Enrollment.class_id)
            .outerjoin(Section, Section.id == Enrollment.section_id)
            .where(Enrollment.student_id == student_id)
            .order_by(AcademicYear.is_current.desc(), AcademicYear.start_date.desc())
            .limit(1)
        )
    ).first()
    if row is None:
        return None, None
    class_name, section_name, year_name = row
    label = " - ".join(part for part in (class_name, section_name) if part) or None
    return label, year_name


async def _guardian_names(db: AsyncSession, student_id: int) -> dict[str, str | None]:
    """Names of the father, mother and guardian (primary guardian first if several)."""
    rows = (
        await db.execute(
            select(Guardian.relation, Guardian.full_name)
            .where(Guardian.student_id == student_id)
            .order_by(Guardian.is_primary.desc(), Guardian.id)
        )
    ).all()
    names: dict[str, str | None] = dict.fromkeys(GUARDIAN_KEYS)
    for relation, full_name in rows:
        if relation.value in names and names[relation.value] is None:
            names[relation.value] = full_name
    return names


async def _next_serial(
    db: AsyncSession, school_id: int, cert_type: CertificateType, year: str
) -> str:
    """BC/2026-27/0001 style: the sequence runs per school, certificate type and academic year, and
    cancelled certificates keep their number (a serial is never reused)."""
    prefix = f"{SERIAL_CODE[cert_type]}/{year}/"
    last = await db.scalar(
        select(Certificate.serial_no)
        .where(
            Certificate.school_id == school_id,
            Certificate.serial_no.startswith(prefix, autoescape=True),
        )
        .order_by(func.length(Certificate.serial_no).desc(), Certificate.serial_no.desc())
        .limit(1)
    )
    seq = 0
    if last is not None:
        try:
            seq = int(str(last)[len(prefix) :])
        except ValueError:
            seq = 0
    return f"{prefix}{seq + 1:04d}"


# ---- listing and prefill ----


def _filtered(
    stmt: AnySelect, actor: User, q: str | None, cert_type: CertificateType | None
) -> AnySelect:
    stmt = scope_certificates(stmt, actor)
    if cert_type is not None:
        stmt = stmt.where(Certificate.type == cert_type)
    if q:
        pattern = _like(q)
        matching_students = select(Student.id).where(
            or_(
                (Student.first_name + " " + Student.last_name).ilike(pattern, escape="\\"),
                Student.admission_no.ilike(pattern, escape="\\"),
            )
        )
        stmt = stmt.where(
            or_(
                Certificate.serial_no.ilike(pattern, escape="\\"),
                Certificate.student_id.in_(matching_students),
            )
        )
    return stmt


async def list_certificates(
    db: AsyncSession,
    actor: User,
    *,
    q: str | None,
    cert_type: CertificateType | None,
    page: int,
    page_size: int,
) -> CertificatePage:
    total = await db.scalar(_filtered(select(func.count(Certificate.id)), actor, q, cert_type))
    rows = await db.scalars(
        _filtered(select(Certificate), actor, q, cert_type)
        .order_by(Certificate.created_at.desc(), Certificate.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return CertificatePage(
        items=[_out(c) for c in rows],
        total=int(total or 0),
        page=page,
        page_size=page_size,
    )


async def prefill(
    db: AsyncSession, actor: User, student_id: int, cert_type: CertificateType
) -> PrefillOut:
    student = await _student_in_reach(db, actor, student_id)
    class_label, _year = await _placement(db, student.id)
    dues: int | None = None
    if actor.role != Role.CLERK and await settings_service.feature_enabled(
        db, student.school_id, "fees"
    ):
        dues = (await fees_service.dues_by_student(db, [student.id])).get(student.id, 0)
    existing = await db.scalar(
        _filtered(select(Certificate.serial_no), actor, None, cert_type)
        .where(
            Certificate.student_id == student.id,
            Certificate.status == CertificateStatus.ISSUED,
        )
        .order_by(Certificate.id.desc())
        .limit(1)
    )
    return PrefillOut(
        student_id=student.id,
        student_name=f"{student.first_name} {student.last_name}".strip(),
        admission_no=student.admission_no,
        class_label=class_label,
        admission_date=student.admission_date,
        date_of_birth=student.date_of_birth,
        is_active=student.status == StudentStatus.ACTIVE,
        dues_paise=dues,
        existing_serial=existing,
    )


async def get_certificate(db: AsyncSession, actor: User, cert_id: int) -> CertificateOut:
    return _out(await _load(db, actor, cert_id))


# ---- issuing ----


async def _check_leaving(db: AsyncSession, data: CertificateIn, student: Student) -> None:
    """Transfer and leaving rules: the date, one issued leaving certificate per student, and no
    unpaid fees unless the issuer allows it. Dues are checked whatever the fees switch says."""
    if data.leaving_date is None:  # the schema requires it for these types
        raise _unprocessable("leaving_date is required", "validation_error")
    if data.leaving_date < student.admission_date:
        raise _unprocessable(
            "leaving_date cannot be before the admission date", "leaving_before_admission"
        )
    issued = await db.scalar(
        select(Certificate.id)
        .where(
            Certificate.student_id == student.id,
            Certificate.status == CertificateStatus.ISSUED,
            Certificate.type.in_(LEAVING_TYPES),
        )
        .limit(1)
    )
    if issued is not None:
        raise _conflict(
            "This student already has an issued transfer or leaving certificate",
            "certificate_exists",
        )
    if not data.allow_dues:
        owed = (await fees_service.dues_by_student(db, [student.id])).get(student.id, 0)
        if owed > 0:
            raise _conflict("This student has unpaid fees; confirm to issue anyway", "dues_pending")


def _snapshot(
    *,
    school_name: str | None,
    branch_name: str | None,
    student: Student,
    class_label: str | None,
    academic_year: str | None,
    guardians: dict[str, str | None],
    data: CertificateIn,
) -> dict[str, Any]:
    """Everything the certificate prints, frozen at issue. No contact details, no addresses and
    no government identifiers other than the PEN (transfer and leaving only)."""
    is_bonafide = data.type == CertificateType.BONAFIDE
    snap: dict[str, Any] = {
        "school_name": school_name or "",
        "branch_name": branch_name or "",
        "student_name": f"{student.first_name} {student.last_name}".strip(),
        "admission_no": student.admission_no,
        "gender": student.gender.value,
        "date_of_birth": student.date_of_birth.isoformat(),
        "guardians": {key: guardians.get(key) for key in GUARDIAN_KEYS},
        "class_label": class_label,
        "academic_year": academic_year,
        "admission_date": student.admission_date.isoformat(),
        "previous_school": student.previous_school,
        "purpose": data.purpose if is_bonafide else None,
    }
    if not is_bonafide:
        snap.update(
            leaving_date=data.leaving_date.isoformat() if data.leaving_date else None,
            reason=data.reason,
            conduct=data.conduct,
            remarks=data.remarks,
            pen=student.pen,
        )
    return snap


async def issue(db: AsyncSession, actor: User, data: CertificateIn) -> CertificateOut:
    if actor.school_id is None or actor.role not in CERTIFICATE_ROLES:
        raise _forbidden()
    is_bonafide = data.type == CertificateType.BONAFIDE
    if not is_bonafide and actor.role not in CERTIFICATE_LEAVING_ROLES:
        raise _forbidden()
    if data.issued_on > today():
        raise _unprocessable("issued_on cannot be in the future", "future_date")

    school_id = actor.school_id
    # Issuing is serialised per school (a row lock on PostgreSQL; SQLite serialises writes), so the
    # one-leaving-certificate check and the serial numbers cannot race.
    await db.execute(select(School.id).where(School.id == school_id).with_for_update())
    student = await _student_in_reach(db, actor, data.student_id)
    if is_bonafide and student.status != StudentStatus.ACTIVE:
        raise _unprocessable(
            "Only an active student can get a bonafide certificate", "student_not_active"
        )
    year = await _current_year(db, school_id)
    if year is None:
        raise _unprocessable(
            "Set the current academic year before issuing certificates", "no_current_year"
        )
    if not is_bonafide:
        await _check_leaving(db, data, student)

    class_label, academic_year = await _placement(db, student.id)
    snapshot = _snapshot(
        school_name=await db.scalar(select(School.name).where(School.id == school_id)),
        branch_name=await db.scalar(select(Branch.name).where(Branch.id == student.branch_id)),
        student=student,
        class_label=class_label,
        academic_year=academic_year,
        guardians=await _guardian_names(db, student.id),
        data=data,
    )
    # Mark-left applies to an active student only; it is remembered so cancelling can undo it.
    previous: StudentStatus | None = None
    if not is_bonafide and data.mark_left and student.status == StudentStatus.ACTIVE:
        previous = student.status
        student.status = STATUS_SET_BY[data.type]

    cert = Certificate(
        school_id=school_id,
        branch_id=student.branch_id,
        student_id=student.id,
        type=data.type,
        serial_no=await _next_serial(db, school_id, data.type, year.name),
        issued_on=data.issued_on,
        purpose=data.purpose if is_bonafide else None,
        leaving_date=None if is_bonafide else data.leaving_date,
        reason=None if is_bonafide else data.reason,
        conduct=None if is_bonafide else data.conduct,
        remarks=None if is_bonafide else data.remarks,
        data=snapshot,
        status=CertificateStatus.ISSUED,
        previous_student_status=previous,
        issued_by=actor.id,
    )
    db.add(cert)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _conflict(
            "Another certificate was issued at the same time; reload and try again",
            "certificate_conflict",
        ) from None
    await audit.record(
        db,
        actor,
        "certificate.issued",
        "certificate",
        cert.id,
        detail={"type": cert.type.value, "serial_no": cert.serial_no},
        school_id=school_id,
        branch_id=cert.branch_id,
    )
    await db.commit()
    await db.refresh(cert)
    return _out(cert)


# ---- cancelling ----


async def cancel(
    db: AsyncSession, actor: User, cert_id: int, data: CertificateCancelIn
) -> CertificateOut:
    if actor.role not in CERTIFICATE_LEAVING_ROLES:
        raise _forbidden()
    cert = await _load(db, actor, cert_id, lock=True)
    if cert.status != CertificateStatus.ISSUED:
        raise _conflict("This certificate is already cancelled", "certificate_cancelled")
    cert.status = CertificateStatus.CANCELLED
    cert.cancelled_by = actor.id
    cert.cancelled_at = utcnow()
    cert.cancel_reason = data.reason
    # Undo mark-left, but only if the student still has the status this certificate set (if they
    # were reactivated or moved on since, their current status is left alone).
    if cert.previous_student_status is not None:
        student: Student | None = await db.scalar(
            select(Student).where(
                Student.id == cert.student_id, Student.school_id == cert.school_id
            )
        )
        if student is not None and student.status == STATUS_SET_BY.get(cert.type):
            student.status = cert.previous_student_status
    await audit.record(
        db,
        actor,
        "certificate.cancelled",
        "certificate",
        cert.id,
        detail={"type": cert.type.value, "serial_no": cert.serial_no},
        school_id=cert.school_id,
        branch_id=cert.branch_id,
    )
    await db.commit()
    await db.refresh(cert)
    return _out(cert)


# ---- PDF data ----


async def pdf_data(
    db: AsyncSession, actor: User, cert_id: int, *, duplicate: bool
) -> dict[str, Any]:
    cert = await _load(db, actor, cert_id)
    logo_png = await db.scalar(
        select(SchoolLogo.data).where(SchoolLogo.school_id == cert.school_id)
    )
    cancelled_on = as_utc(cert.cancelled_at).astimezone(IST).date() if cert.cancelled_at else None
    return {
        "type": cert.type.value,
        "serial_no": cert.serial_no,
        "issued_on": cert.issued_on,
        "logo_png": logo_png,
        "duplicate": duplicate,
        "cancelled": cert.status == CertificateStatus.CANCELLED,
        "cancelled_on": cancelled_on,
        "cancel_reason": cert.cancel_reason,
        "data": cert.data,
    }
