"""Data exports: a user's own account data and a student's record (JSON download).

Never included: password hashes, tokens, two-factor secrets or recovery codes.
"""

from typing import Any

from fastapi import status
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.base import utcnow
from app.modules.attendance.models import AttendanceRecord
from app.modules.audit import service as audit
from app.modules.audit.models import AuditLog
from app.modules.certificates.models import Certificate
from app.modules.consent import service as consent_service
from app.modules.consent.models import PolicyAcceptance
from app.modules.datarights.models import DataRequest
from app.modules.fees.models import Invoice, Payment
from app.modules.library import service as library_service
from app.modules.notifications import service as alerts_service
from app.modules.settings import service as settings_service
from app.modules.settings.models import UserPreference
from app.modules.staff.models import (
    LeaveRequest,
    LeaveType,
    PayrollRun,
    PayrollStatus,
    Payslip,
    SalaryLine,
    StaffProfile,
)
from app.modules.students import service as students_service
from app.modules.users.models import Role, User

AUDIT_LIMIT = 500
# Who may download a whole student record: the school owner, the branch's management and
# headmaster, the family (parents) and platform admins. Teachers, clerks and accountants can see
# a student but cannot take the record out. A student's own login never can.
STUDENT_EXPORT_ROLES = frozenset(
    {Role.SUPER_ADMIN, Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER, Role.PARENT}
)


async def _staff_section(db: AsyncSession, user: User) -> dict[str, Any] | None:
    """The signed-in staff member's own employment data (None for people who are not staff).
    Draft payroll runs are left out, as on the payslips screen."""
    if user.school_id is None:
        return None
    profile = await db.scalar(
        select(StaffProfile).where(
            StaffProfile.user_id == user.id, StaffProfile.school_id == user.school_id
        )
    )
    leave = (
        await db.execute(
            select(LeaveRequest, LeaveType.name)
            .join(LeaveType, LeaveType.id == LeaveRequest.leave_type_id)
            .where(LeaveRequest.user_id == user.id, LeaveRequest.school_id == user.school_id)
            .order_by(LeaveRequest.id)
        )
    ).all()
    lines = (
        await db.scalars(
            select(SalaryLine)
            .where(SalaryLine.user_id == user.id, SalaryLine.school_id == user.school_id)
            .order_by(SalaryLine.id)
        )
    ).all()
    slips = (
        await db.execute(
            select(Payslip, PayrollRun)
            .join(PayrollRun, PayrollRun.id == Payslip.run_id)
            .where(
                Payslip.user_id == user.id,
                Payslip.school_id == user.school_id,
                PayrollRun.status == PayrollStatus.FINALISED,
            )
            .order_by(PayrollRun.year, PayrollRun.month)
        )
    ).all()
    if profile is None and not leave and not lines and not slips:
        return None
    fields = (
        "employee_code",
        "designation",
        "department",
        "joining_date",
        "leaving_date",
        "qualification",
        "date_of_birth",
        "address",
        "emergency_contact",
    )
    return {
        "profile": {f: getattr(profile, f) for f in fields} if profile else None,
        "leave_requests": [
            {
                "type": name,
                "from_date": r.from_date,
                "to_date": r.to_date,
                "days": r.half_days / 2,
                "reason": r.reason,
                "status": r.status.value,
                "decision_note": r.decision_note,
            }
            for r, name in leave
        ],
        "salary_lines": [
            {"name": s.name, "kind": s.kind.value, "amount_paise": s.amount_paise} for s in lines
        ],
        "payslips": [
            {
                "year": run.year,
                "month": run.month,
                "gross_paise": s.gross_paise,
                "deductions_paise": s.deductions_paise,
                "loss_of_pay_paise": s.loss_of_pay_paise,
                "net_paise": s.net_paise,
                "lines": s.lines,
                "paid_on": s.paid_on,
            }
            for s, run in slips
        ],
    }


async def me_export(db: AsyncSession, user: User) -> dict[str, Any]:
    prefs = await db.scalars(select(UserPreference).where(UserPreference.user_id == user.id))
    accepted = await db.scalars(
        select(PolicyAcceptance)
        .where(PolicyAcceptance.user_id == user.id)
        .order_by(PolicyAcceptance.id)
    )
    requests = await db.scalars(
        select(DataRequest)
        .where(DataRequest.requester_user_id == user.id)
        .order_by(DataRequest.id)
    )
    entries = await db.scalars(
        select(AuditLog)
        .where(AuditLog.actor_user_id == user.id)
        .order_by(AuditLog.id.desc())
        .limit(AUDIT_LIMIT)
    )
    data: dict[str, Any] = {
        "exported_at": utcnow(),
        "account": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "phone": user.phone,
            "role": user.role.value,
            "school_id": user.school_id,
            "branch_id": user.branch_id,
            "is_active": user.is_active,
            "mfa_enabled": user.mfa_enabled,
            "created_at": user.created_at,
        },
        "preferences": [{"key": p.key, "value": p.value} for p in prefs],
        "policy_acceptances": [
            {"policy": a.policy.value, "version": a.version, "accepted_at": a.accepted_at}
            for a in accepted
        ],
        "data_requests": [
            {
                "id": r.id,
                "type": r.type.value,
                "status": r.status.value,
                "student_id": r.student_id,
                "message": r.message,
                "response_note": r.response_note,
                "created_at": r.created_at,
                "due_on": r.due_on,
            }
            for r in requests
        ],
        # Library loans about this person: their own (staff), or their own and their children's
        # (families). None for platform admins, who have no library.
        "library_loans": await library_service.export_own_loans(db, user),
        "alerts": await alerts_service.export_own(db, user),
        "audit_entries_as_actor": [
            {
                "at": e.at,
                "action": e.action,
                "entity_type": e.entity_type,
                "entity_id": e.entity_id,
                "outcome": e.outcome,
                "ip": e.ip,
                "detail": e.detail,
            }
            for e in entries
        ],
        "staff": await _staff_section(db, user),
    }
    await audit.record(db, user, "user.exported", "user", user.id, commit=True)
    return jsonable_encoder(data)  # type: ignore[no-any-return]


async def student_export(db: AsyncSession, actor: User, student_id: int) -> dict[str, Any]:
    if actor.role not in STUDENT_EXPORT_ROLES:
        raise ApiError(status.HTTP_403_FORBIDDEN, "Not allowed", "forbidden")
    detail = await students_service.get_student(
        db, actor, student_id, log_view=False
    )  # 404 out of scope
    student = detail.model_dump(mode="json")
    guardians = [
        {k: v for k, v in g.items() if k not in ("user_id", "student_id")}
        for g in student.pop("guardians")
    ]
    student.pop("user_id", None)
    enrollments = student.pop("enrollments")
    student.pop("current_enrollment", None)
    student.pop("primary_guardian", None)

    omitted: list[str] = []
    portal = {"fees": True, "attendance": True}
    if actor.role == Role.PARENT:
        v = await settings_service.resolve_many(
            db,
            ["portal.parent_sees_fees", "portal.parent_sees_attendance"],
            settings_service.Ctx(school_id=actor.school_id),
        )
        portal = {
            "fees": bool(v["portal.parent_sees_fees"]),
            "attendance": bool(v["portal.parent_sees_attendance"]),
        }

    attendance: list[dict[str, Any]] | None = None
    if portal["attendance"]:
        rows = await db.scalars(
            select(AttendanceRecord)
            .where(AttendanceRecord.student_id == student_id)
            .order_by(AttendanceRecord.date)
        )
        attendance = [
            {"date": r.date, "status": r.status.value, "remark": r.remark} for r in rows
        ]
    else:
        omitted.append("attendance")

    fees: dict[str, Any] | None = None
    if portal["fees"]:
        invoices = (
            await db.scalars(
                select(Invoice).where(Invoice.student_id == student_id).order_by(Invoice.id)
            )
        ).all()
        numbers = {i.id: i.invoice_no for i in invoices}
        payments = await db.scalars(
            select(Payment).where(Payment.student_id == student_id).order_by(Payment.id)
        )
        fees = {
            "invoices": [
                {
                    "invoice_no": i.invoice_no,
                    "title": i.title,
                    "due_date": i.due_date,
                    "gross_paise": i.gross_paise,
                    "discount_paise": i.discount_paise,
                    "cancelled": i.status_cancelled,
                }
                for i in invoices
            ],
            "payments": [
                {
                    "receipt_no": p.receipt_no,
                    "invoice_no": numbers.get(p.invoice_id),
                    "amount_paise": p.amount_paise,
                    "method": p.method.value,
                    "paid_on": p.paid_on,
                    "status": p.status.value,
                }
                for p in payments
            ],
        }
    else:
        omitted.append("fees")

    certificates = await db.scalars(
        select(Certificate)
        .where(Certificate.student_id == student_id, Certificate.school_id == detail.school_id)
        .order_by(Certificate.id)
    )
    library_loans: list[dict[str, Any]] | None = None
    if actor.role == Role.SUPER_ADMIN:
        omitted.append("library_loans")  # platform admins have no library access
    else:
        library_loans = await library_service.export_student_loans(
            db, student_id, detail.school_id
        )
    consents = await consent_service.get_consents(db, actor, student_id)
    alerts = await alerts_service.export_student(db, actor, student_id, detail.school_id)
    data: dict[str, Any] = {
        "exported_at": utcnow(),
        "student": student,
        "guardians": guardians,
        "enrollments": enrollments,
        "attendance": attendance,
        "fees": fees,
        "certificates": [
            {
                "serial_no": c.serial_no,
                "type": c.type.value,
                "status": c.status.value,
                "issued_on": c.issued_on,
                "purpose": c.purpose,
                "printed_details": c.data,
            }
            for c in certificates
        ],
        "library_loans": library_loans,
        "alerts": alerts,
        "consents": consents.model_dump(mode="json"),
        "omitted_sections": omitted,
    }
    await audit.record(
        db, actor, "student.exported", "student", student_id,
        detail={"scope": "single"}, school_id=detail.school_id, branch_id=detail.branch_id,
        commit=True,
    )
    return jsonable_encoder(data)  # type: ignore[no-any-return]
