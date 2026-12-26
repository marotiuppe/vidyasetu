"""Who of the students may still sign in."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.students.models import Student, StudentStatus
from app.modules.users.models import User


async def student_has_left(db: AsyncSession, user: User) -> bool:
    """True when this student account belongs to a record that is no longer active (left,
    transferred or passed out). Read on every request, so a change of status applies at once
    and reverting it restores access."""
    status = await db.scalar(
        select(Student.status).where(
            Student.user_id == user.id, Student.school_id == user.school_id
        )
    )
    return status is not None and status != StudentStatus.ACTIVE
