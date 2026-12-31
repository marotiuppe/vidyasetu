from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.branches.models import Branch
from app.modules.public.schemas import LegalInfo, MonthCount, SiteInfo, SiteStats
from app.modules.schools.models import School
from app.modules.settings import service as settings_service
from app.modules.students.models import Student, StudentStatus

IST = timezone(timedelta(hours=5, minutes=30))  # no DST, so a fixed offset is exact


async def legal_info(db: AsyncSession, school_code: str | None = None) -> LegalInfo:
    """Legal details: school contacts from that school's settings, operator details from the
    platform settings, each falling back to .env. An unknown school code behaves like none."""
    school = None
    if school_code:
        school = await db.scalar(
            select(School).where(School.code == school_code.lower(), School.is_active.is_(True))
        )
    v = await settings_service.legal_values(db, school.id if school is not None else None)
    return LegalInfo(
        # The public pages count as configured once the operator and the grievance contact
        # are known; the other values are optional.
        configured=bool(v["legal.operator_name"] and v["legal.grievance_officer_email"]),
        school_name=school.name if school is not None else None,
        operator_name=v["legal.operator_name"],
        operator_address=v["legal.operator_address"],
        operator_email=v["legal.operator_email"],
        operator_phone=v["legal.operator_phone"],
        grievance_officer_name=v["legal.grievance_officer_name"],
        grievance_officer_email=v["legal.grievance_officer_email"],
        grievance_officer_phone=v["legal.grievance_officer_phone"],
        grievance_response_days=v["legal.grievance_response_days"],
        security_contact_email=v["legal.security_contact_email"],
        privacy_contact_email=v["legal.privacy_contact_email"],
        hosting_region=v["legal.hosting_region"],
        policy_effective_date=v["legal.policy_effective_date"],
        data_retention_note=v["legal.data_retention_note"],
    )


async def _stats(db: AsyncSession) -> SiteStats:
    """Counts of active records in active schools."""
    schools = await db.scalar(select(func.count(School.id)).where(School.is_active.is_(True))) or 0
    branches = await db.scalar(
        select(func.count(Branch.id))
        .join(School, School.id == Branch.school_id)
        .where(School.is_active.is_(True), Branch.is_active.is_(True))
    )
    students = await db.scalar(
        select(func.count(Student.id))
        .join(School, School.id == Student.school_id)
        .where(School.is_active.is_(True), Student.status == StudentStatus.ACTIVE)
    )
    return SiteStats(
        schools=schools,
        branches=branches or 0,
        students=students or 0,
        growth=await _growth(db),
    )


async def _growth(db: AsyncSession) -> list[MonthCount]:
    """Running total of current students by joining month, for the last 12 months."""
    rows = await db.execute(
        select(Student.admission_date, func.count(Student.id))
        .join(School, School.id == Student.school_id)
        .where(School.is_active.is_(True), Student.status == StudentStatus.ACTIVE)
        .group_by(Student.admission_date)
    )
    joined = [(day.year * 12 + day.month - 1, count) for day, count in rows.all()]
    today = datetime.now(IST)
    last = today.year * 12 + today.month - 1
    return [
        MonthCount(
            month=f"{m // 12}-{m % 12 + 1:02d}",
            students=sum(count for index, count in joined if index <= m),
        )
        for m in range(last - 11, last + 1)
    ]


async def site_info(db: AsyncSession) -> SiteInfo:
    """Platform name, support contact, banner, maintenance text and optional totals."""
    keys = [
        "platform.name",
        "platform.support_contact",
        "platform.announcement_banner",
        "platform.maintenance_message",
        "platform.public_stats",
    ]
    v = await settings_service.resolve_many(db, keys, settings_service.ctx_for())
    return SiteInfo(
        platform_name=v["platform.name"],
        support_contact=v["platform.support_contact"],
        announcement_banner=v["platform.announcement_banner"],
        maintenance_message=v["platform.maintenance_message"],
        stats=await _stats(db) if v["platform.public_stats"] else None,
    )


async def security_txt(db: AsyncSession) -> str | None:
    """RFC 9116 security.txt, or None when no security contact is configured."""
    contact = await settings_service.get_str(db, "legal.security_contact_email")
    if not contact:
        return None
    expires = (datetime.now(UTC) + timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
    # Canonical is omitted: the public origin is not configured and the Host header is not trusted.
    return (
        f"Contact: mailto:{contact}\n"
        f"Expires: {expires}\n"
        "Preferred-Languages: en, mr\n"
    )


def robots_txt() -> str:
    return "User-agent: *\nDisallow: /api/\n"
