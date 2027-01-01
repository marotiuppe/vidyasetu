"""Admission assistant without AI: the school's own question and answer list for the public chat,
and the enquiries the chat collects for staff to call back. No outside service is called."""

import secrets
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.tenant import scope_admission_faqs, scope_admission_leads
from app.db.base import utcnow
from app.modules.academics.models import SchoolClass
from app.modules.admissions import service as admissions_service
from app.modules.admissions.assistant_models import (
    OPEN_LEAD_STATUSES,
    AdmissionFaq,
    AdmissionLead,
    LeadStatus,
)
from app.modules.admissions.assistant_schemas import (
    AssistantOut,
    FaqIn,
    FaqOut,
    FaqPatch,
    FaqPublic,
    LeadIn,
    LeadOut,
    LeadPage,
    LeadPatch,
    LeadReference,
)
from app.modules.audit import service as audit
from app.modules.branches.models import Branch
from app.modules.schools.models import School
from app.modules.settings import service as settings_service
from app.modules.users.models import Role, User

ASSISTANT_SETTING = "admissions.assistant_enabled"
MAX_FAQS_PER_SCHOOL = 100
MAX_NEW_LEADS_PER_DAY = 500
DEDUPE_WINDOW = timedelta(hours=24)
MAX_VISIT_DAYS_AHEAD = 90
# India has no daylight saving time, so a fixed offset gives the school's calendar date exactly.
_IST = timezone(timedelta(hours=5, minutes=30))

# Who may change chat answers: the owner (every branch) and management (their own branch only).
FAQ_WRITE_ROLES = frozenset({Role.SCHOOL_OWNER, Role.MANAGEMENT})


def _hidden() -> ApiError:
    return ApiError(status.HTTP_404_NOT_FOUND, "Not found", "not_found")


def _forbidden(detail: str) -> ApiError:
    return ApiError(status.HTTP_403_FORBIDDEN, detail, "forbidden")


def _not_found(what: str) -> ApiError:
    return ApiError(status.HTTP_404_NOT_FOUND, f"{what} not found", "not_found")


def _unprocessable(detail: str, code: str) -> ApiError:
    return ApiError(status.HTTP_422_UNPROCESSABLE_ENTITY, detail, code)


def today_ist() -> date:
    return datetime.now(_IST).date()


def _reference() -> str:
    """A random acknowledgement, the same for a new enquiry, a repeat and a bot, so the reply
    never shows whether a phone number was already known. It identifies nothing."""
    return f"ENQ-{secrets.token_hex(6).upper()}"


def phone_key(phone: str) -> str:
    """Last ten digits, so +91 and a plain number match. Used only to spot repeat enquiries."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else digits


def _name_key(name: str | None) -> str:
    return " ".join((name or "").split()).casefold()


async def _branch_names(db: AsyncSession, branch_ids: set[int]) -> dict[int, str]:
    if not branch_ids:
        return {}
    rows = await db.execute(select(Branch.id, Branch.name).where(Branch.id.in_(branch_ids)))
    return dict(rows.all())


# ---- public chat ----


async def public_assistant(db: AsyncSession, code: str) -> AssistantOut:
    school = await admissions_service.public_school(db, code)
    if not await settings_service.get_bool(db, ASSISTANT_SETTING, school_id=school.id):
        return AssistantOut(enabled=False, faqs=[])
    rows = await db.scalars(
        select(AdmissionFaq)
        .where(AdmissionFaq.school_id == school.id, AdmissionFaq.active.is_(True))
        .order_by(AdmissionFaq.sort_order, AdmissionFaq.id)
    )
    return AssistantOut(
        enabled=True,
        faqs=[
            FaqPublic(
                id=f.id,
                question=f.question,
                answer=f.answer,
                keywords=f.keywords,
                language=f.language,
                branch_id=f.branch_id,
            )
            for f in rows
        ],
    )


async def submit_lead(db: AsyncSession, code: str, data: LeadIn) -> LeadReference:
    school = await admissions_service.public_school(db, code)
    if not await settings_service.get_bool(db, ASSISTANT_SETTING, school_id=school.id):
        raise _hidden()
    if data.website.strip():
        # Honeypot: a bot filled the hidden field. Answer like a real save, store nothing.
        return LeadReference(reference=_reference())

    today = today_ist()
    visit = data.preferred_visit_date
    if visit is not None and not (today <= visit <= today + timedelta(days=MAX_VISIT_DAYS_AHEAD)):
        raise _unprocessable("Choose a visit date within the next 90 days", "invalid_visit_date")

    branch: Branch | None = None
    if data.branch_id is not None:
        branch = await db.scalar(
            select(Branch).where(
                Branch.id == data.branch_id,
                Branch.school_id == school.id,
                Branch.is_active.is_(True),
            )
        )
        if branch is None:
            raise _unprocessable("Choose a branch of this school", "invalid_branch")
    if data.class_id is not None:
        found = None
        if branch is not None:
            found = await db.scalar(
                select(SchoolClass.id).where(
                    SchoolClass.id == data.class_id,
                    SchoolClass.branch_id == branch.id,
                    SchoolClass.school_id == school.id,
                )
            )
        if found is None:
            raise _unprocessable("Class does not belong to the chosen branch", "invalid_class")

    # One enquiry at a time per school, so a double click cannot pass the repeat check twice and
    # the daily cap holds. NO KEY UPDATE leaves other inserts that refer to the school free.
    lock = select(School.id).where(School.id == school.id).with_for_update(key_share=True)
    await db.execute(lock)
    now = utcnow()
    window_start = now - DEDUPE_WINDOW
    open_recent = await db.execute(
        select(AdmissionLead.phone, AdmissionLead.student_name).where(
            AdmissionLead.school_id == school.id,
            AdmissionLead.created_at >= window_start,
            AdmissionLead.lead_status.in_(OPEN_LEAD_STATUSES),
        )
    )
    wanted_phone, wanted_student = phone_key(data.phone), _name_key(data.student_name)
    for phone, student in open_recent.all():
        if phone_key(phone) == wanted_phone and _name_key(student) == wanted_student:
            # Same family and child already in the queue: add nothing, reply as for a new one.
            return LeadReference(reference=_reference())

    created_today = await db.scalar(
        select(func.count(AdmissionLead.id)).where(
            AdmissionLead.school_id == school.id,
            AdmissionLead.created_at >= window_start,
        )
    )
    if (created_today or 0) >= MAX_NEW_LEADS_PER_DAY:
        raise ApiError(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "The school is receiving many enquiries today. Please call the school.",
            "daily_limit",
        )

    lead = AdmissionLead(
        school_id=school.id,
        branch_id=branch.id if branch is not None else None,
        class_id=data.class_id,
        parent_name=data.parent_name,
        student_name=data.student_name,
        phone=data.phone,
        preferred_visit_date=visit,
        chat_history=list(data.questions),
        lead_status=LeadStatus.NEW,
        consent_at=now,
    )
    db.add(lead)
    await db.flush()
    await audit.record(
        db, None, "admission.enquiry_received", "admission_lead", lead.id,
        school_id=school.id, branch_id=lead.branch_id,
    )
    await db.commit()
    return LeadReference(reference=_reference())


# ---- staff: enquiries ----


async def _lead_outs(db: AsyncSession, leads: Sequence[AdmissionLead]) -> list[LeadOut]:
    """Output rows with branch and class names, in two queries (no N+1)."""
    if not leads:
        return []
    branch_ids = {x.branch_id for x in leads if x.branch_id is not None}
    class_ids = {x.class_id for x in leads if x.class_id is not None}
    branch_names = await _branch_names(db, branch_ids)
    class_names: dict[int, str] = {}
    if class_ids:
        class_names = dict(
            (
                await db.execute(
                    select(SchoolClass.id, SchoolClass.name).where(SchoolClass.id.in_(class_ids))
                )
            ).all()
        )
    return [
        LeadOut(
            id=x.id,
            parent_name=x.parent_name,
            student_name=x.student_name,
            phone=x.phone,
            branch_id=x.branch_id,
            branch_name=branch_names.get(x.branch_id) if x.branch_id is not None else None,
            class_id=x.class_id,
            class_name=class_names.get(x.class_id) if x.class_id is not None else None,
            preferred_visit_date=x.preferred_visit_date,
            lead_status=x.lead_status,
            note=x.note,
            chat_history=list(x.chat_history or []),
            created_at=x.created_at,
        )
        for x in leads
    ]


async def _get_lead(db: AsyncSession, actor: User, lead_id: int) -> AdmissionLead:
    lead: AdmissionLead | None = await db.scalar(
        scope_admission_leads(select(AdmissionLead), actor).where(AdmissionLead.id == lead_id)
    )
    if lead is None:
        raise _not_found("Enquiry")
    return lead


async def list_leads(
    db: AsyncSession,
    actor: User,
    *,
    status_filter: LeadStatus | None,
    page: int,
    page_size: int,
) -> LeadPage:
    stmt = scope_admission_leads(select(AdmissionLead), actor)
    if status_filter is not None:
        stmt = stmt.where(AdmissionLead.lead_status == status_filter)
    total = await db.scalar(
        select(func.count()).select_from(stmt.with_only_columns(AdmissionLead.id).subquery())
    )
    rows = list(
        await db.scalars(
            stmt.order_by(AdmissionLead.created_at.desc(), AdmissionLead.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return LeadPage(
        items=await _lead_outs(db, rows), total=total or 0, page=page, page_size=page_size
    )


async def update_lead(db: AsyncSession, actor: User, lead_id: int, data: LeadPatch) -> LeadOut:
    lead = await _get_lead(db, actor, lead_id)
    changes = data.model_dump(exclude_unset=True)
    if "lead_status" in changes and changes["lead_status"] is None:
        raise _unprocessable("lead_status cannot be null", "required_field")
    for field, value in changes.items():
        setattr(lead, field, value)
    if changes:
        await audit.record(
            db, actor, "admission.lead_updated", "admission_lead", lead.id,
            detail={"fields": ",".join(sorted(changes))},
            school_id=lead.school_id, branch_id=lead.branch_id,
        )
    await db.commit()
    return (await _lead_outs(db, [lead]))[0]


# ---- staff: chat answers ----


def _can_write(actor: User, branch_id: int | None) -> bool:
    if actor.role == Role.SCHOOL_OWNER:
        return True
    return (
        actor.role == Role.MANAGEMENT
        and actor.branch_id is not None
        and branch_id == actor.branch_id
    )


async def _faq_outs(db: AsyncSession, faqs: Sequence[AdmissionFaq]) -> list[FaqOut]:
    branch_names = await _branch_names(db, {f.branch_id for f in faqs if f.branch_id is not None})
    return [
        FaqOut(
            id=f.id,
            branch_id=f.branch_id,
            branch_name=branch_names.get(f.branch_id) if f.branch_id is not None else None,
            question=f.question,
            answer=f.answer,
            keywords=f.keywords,
            language=f.language,
            sort_order=f.sort_order,
            active=f.active,
            created_at=f.created_at,
            updated_at=f.updated_at,
        )
        for f in faqs
    ]


async def _get_faq(db: AsyncSession, actor: User, faq_id: int) -> AdmissionFaq:
    faq: AdmissionFaq | None = await db.scalar(
        scope_admission_faqs(select(AdmissionFaq), actor).where(AdmissionFaq.id == faq_id)
    )
    if faq is None:
        raise _not_found("Answer")
    return faq


async def list_faqs(db: AsyncSession, actor: User) -> list[FaqOut]:
    rows = await db.scalars(
        scope_admission_faqs(select(AdmissionFaq), actor).order_by(
            AdmissionFaq.sort_order, AdmissionFaq.id
        )
    )
    return await _faq_outs(db, list(rows))


async def create_faq(db: AsyncSession, actor: User, data: FaqIn) -> FaqOut:
    if actor.role not in FAQ_WRITE_ROLES or actor.school_id is None:
        raise _forbidden("Only the school owner or management can change chat answers")
    branch_id = data.branch_id
    if actor.role == Role.MANAGEMENT:
        if actor.branch_id is None:
            raise _forbidden("Only the school owner can change chat answers for every branch")
        if "branch_id" not in data.model_fields_set:
            # Omitted: the answer goes to the manager's own branch.
            branch_id = actor.branch_id
        if branch_id != actor.branch_id:
            # Explicit null (every branch) or another branch: owner only.
            raise _forbidden("Management can change chat answers of its own branch only")
    elif branch_id is not None:
        found = await db.scalar(
            select(Branch.id).where(Branch.id == branch_id, Branch.school_id == actor.school_id)
        )
        if found is None:
            raise _unprocessable("Choose a branch of this school", "invalid_branch")

    count = await db.scalar(
        select(func.count(AdmissionFaq.id)).where(AdmissionFaq.school_id == actor.school_id)
    )
    if (count or 0) >= MAX_FAQS_PER_SCHOOL:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            "A school can hold at most 100 chat answers",
            "faq_limit",
        )
    faq = AdmissionFaq(
        school_id=actor.school_id,
        branch_id=branch_id,
        question=data.question,
        answer=data.answer,
        keywords=data.keywords,
        language=data.language,
        sort_order=data.sort_order,
        active=data.active,
    )
    db.add(faq)
    await db.flush()
    await audit.record(
        db, actor, "admission.faq_created", "admission_faq", faq.id,
        detail={"language": data.language}, school_id=actor.school_id, branch_id=branch_id,
    )
    await db.commit()
    return (await _faq_outs(db, [faq]))[0]


async def update_faq(db: AsyncSession, actor: User, faq_id: int, data: FaqPatch) -> FaqOut:
    faq = await _get_faq(db, actor, faq_id)
    if not _can_write(actor, faq.branch_id):
        raise _forbidden("Only the school owner or management of the branch can change this answer")
    changes = data.model_dump(exclude_unset=True)
    for field in ("question", "answer", "language", "sort_order", "active"):
        if field in changes and changes[field] is None:
            raise _unprocessable(f"{field} cannot be null", "required_field")
    for field, value in changes.items():
        setattr(faq, field, value)
    if changes:
        await audit.record(
            db, actor, "admission.faq_updated", "admission_faq", faq.id,
            detail={"fields": ",".join(sorted(changes))},
            school_id=faq.school_id, branch_id=faq.branch_id,
        )
    await db.commit()
    return (await _faq_outs(db, [faq]))[0]


async def delete_faq(db: AsyncSession, actor: User, faq_id: int) -> None:
    faq = await _get_faq(db, actor, faq_id)
    if not _can_write(actor, faq.branch_id):
        raise _forbidden("Only the school owner or management of the branch can delete this answer")
    await db.delete(faq)
    await audit.record(
        db, actor, "admission.faq_deleted", "admission_faq", faq_id,
        school_id=faq.school_id, branch_id=faq.branch_id,
    )
    await db.commit()
