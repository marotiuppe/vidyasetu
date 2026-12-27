"""Branch moves that wait for the new academic year.

There is no scheduler (the web service may sleep), so the first signed-in request of each day
applies the moves that have become due. It is idempotent.
"""

from datetime import date

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.academics.models import AcademicYear
from app.modules.attendance.service import today
from app.modules.audit import service as audit
from app.modules.fees.models import Invoice
from app.modules.promotion.models import PromotionBatch, PromotionItem
from app.modules.students.models import Enrollment, Student, StudentStatus

_checked: date | None = None


async def apply_due_moves(db: AsyncSession) -> None:
    global _checked
    day = today()
    if _checked == day:
        return
    rows = (
        await db.execute(
            select(PromotionItem, Student, Enrollment.branch_id)
            .join(PromotionBatch, PromotionBatch.id == PromotionItem.batch_id)
            .join(AcademicYear, AcademicYear.id == PromotionBatch.to_year_id)
            .join(Student, Student.id == PromotionItem.student_id)
            .outerjoin(Enrollment, Enrollment.id == PromotionItem.to_enrollment_id)
            .where(
                PromotionItem.move_pending,
                PromotionBatch.undone_at.is_(None),
                AcademicYear.start_date <= day,
            )
            .with_for_update(of=PromotionItem)
        )
    ).all()
    for item, student, enrolled_branch in rows:
        item.move_pending = False
        # A student who left, or whose new class was changed since, stays where they are.
        if (
            student.status != StudentStatus.ACTIVE
            or student.branch_id != item.from_branch_id
            or enrolled_branch != item.to_branch_id
        ):
            continue
        student.branch_id = item.to_branch_id
        if item.carry_invoice_id is not None:
            await db.execute(
                update(Invoice)
                .where(Invoice.id == item.carry_invoice_id)
                .values(branch_id=item.to_branch_id)
            )
        await audit.record(
            db,
            None,
            "promotion.moved",
            "student",
            student.id,
            school_id=item.school_id,
            branch_id=item.to_branch_id,
        )
    if rows:
        await db.commit()
    _checked = day
