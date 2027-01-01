"""Central tenant isolation. All tenant-owned queries must be filtered through here."""

from datetime import date
from typing import Any

from sqlalchemy import Select, and_, exists, false, or_, select

from app.modules.academics.models import AcademicYear
from app.modules.admissions.assistant_models import AdmissionFaq, AdmissionLead
from app.modules.admissions.models import AdmissionApplication
from app.modules.attendance.models import Holiday
from app.modules.branches.models import Branch
from app.modules.certificates.models import Certificate
from app.modules.exams.models import GradeScale
from app.modules.fees.models import FeeReceiptSubmission
from app.modules.library.models import LibraryBook, LibraryLoan
from app.modules.notices.models import Notice, TargetType
from app.modules.notifications.models import NotificationLog
from app.modules.promotion.models import PromotionBatch, PromotionItem
from app.modules.staff.models import LeaveRequest
from app.modules.students.models import Enrollment, Guardian, Student, StudentStatus
from app.modules.users.models import Role, User

# Staff who may read exam data of their school or branch (teachers enter marks; clerks read).
EXAM_STAFF = frozenset(
    {Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER, Role.TEACHER, Role.CLERK}
)
# Staff who see the staff directory of their school or branch (the owner: whole school).
# The accountant is included: salary lines are set from a staff member's record.
STAFF_DIRECTORY_ROLES = frozenset(
    {Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER, Role.CLERK, Role.ACCOUNTANT}
)
# Staff who handle payroll (salary lines, runs, payslips) of their school or branch.
PAYROLL_ROLES = frozenset({Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.ACCOUNTANT})
# Staff who may decide leave requests (who may decide whom is decided in the staff service).
LEAVE_DECIDER_ROLES = frozenset({Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER})
# Staff who see and print student certificates (bonafide for all four; transfer and leaving
# certificates, and cancelling any, only for the school owner, management and headmaster).
CERTIFICATE_ROLES = frozenset({Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER, Role.CLERK})
CERTIFICATE_LEAVING_ROLES = frozenset({Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER})
# Library: who runs the library (books, copies, loans, fines) of their branch (owner: school).
LIBRARY_MANAGE_ROLES = frozenset(
    {Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER, Role.CLERK}
)
# Who may read the catalogue. Only managers see copies and borrowers; the rest see titles and
# availability of their branch (families: of their children's branches).
LIBRARY_READ_ROLES = LIBRARY_MANAGE_ROLES | frozenset(
    {Role.TEACHER, Role.ACCOUNTANT, Role.STUDENT, Role.PARENT}
)

# Automation (alert switches and the delivery log): the owner sees the whole school, management
# and headmasters their branch. Only the owner and management may change the switches.
AUTOMATION_ROLES = frozenset({Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER})
AUTOMATION_EDIT_ROLES = frozenset({Role.SCHOOL_OWNER, Role.MANAGEMENT})

type AnySelect = Select[*tuple[Any, ...]]


def _family_branches(user: User) -> Any:
    """Branches of a parent's children, or of the student themself. A parent account has no branch
    of its own, so without this it would see every branch of the school."""
    return scope_students(select(Student.branch_id), user)


def scope_branches(stmt: AnySelect, user: User) -> AnySelect:
    """Restrict a branch query to what `user` is allowed to see."""
    if user.role == Role.SUPER_ADMIN:
        return stmt
    if user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(Branch.school_id == user.school_id)
    if user.role in (Role.PARENT, Role.STUDENT):
        return stmt.where(Branch.id.in_(_family_branches(user)))
    if user.branch_id is not None:
        stmt = stmt.where(Branch.id == user.branch_id)
    return stmt


def scope_tenant(stmt: AnySelect, model: Any, user: User) -> AnySelect:
    """Generic scope for any model with `school_id` (and optionally `branch_id`)."""
    if user.role == Role.SUPER_ADMIN:
        return stmt
    if user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(model.school_id == user.school_id)
    if user.role in (Role.PARENT, Role.STUDENT) and hasattr(model, "branch_id"):
        return stmt.where(model.branch_id.in_(_family_branches(user)))
    if user.branch_id is not None and hasattr(model, "branch_id"):
        stmt = stmt.where(model.branch_id == user.branch_id)
    return stmt


def scope_fees(stmt: AnySelect, model: Any, user: User) -> AnySelect:
    """Scope for fee data (heads, structure, invoices, payments) read or changed by fee staff.

    Fee staff see their branch (school owner: the whole school). Super admins, parents, students
    and teachers get nothing here: parents and students reach fees only through `scope_students`.
    """
    if user.role in (Role.SUPER_ADMIN, Role.PARENT, Role.STUDENT, Role.TEACHER):
        return stmt.where(false())
    return scope_tenant(stmt, model, user)


def scope_receipt_submissions(stmt: AnySelect, user: User) -> AnySelect:
    """Fee receipt uploads. Parents and students see the uploads for their own children (through
    `scope_students`); fee staff see their branch (school owner: the whole school)."""
    if user.role in (Role.PARENT, Role.STUDENT):
        if user.school_id is None:
            return stmt.where(false())
        # correlate(None): the student subquery must not be correlated with an outer Student join.
        own = scope_students(select(Student.id), user).correlate(None)
        return stmt.where(FeeReceiptSubmission.student_id.in_(own))
    return scope_fees(stmt, FeeReceiptSubmission, user)


def scope_admissions(stmt: AnySelect, user: User) -> AnySelect:
    """Admission applications: the school owner sees the whole school, other staff only their
    branch. A branch-level user without a branch sees nothing (never the whole school)."""
    if user.role == Role.SUPER_ADMIN or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(AdmissionApplication.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(false())
    return stmt.where(AdmissionApplication.branch_id == user.branch_id)


ADMISSIONS_STAFF_ROLES = frozenset(
    {Role.SCHOOL_OWNER, Role.MANAGEMENT, Role.HEADMASTER, Role.CLERK}
)


def scope_admission_leads(stmt: AnySelect, user: User) -> AnySelect:
    """Admission enquiries (any select that includes `AdmissionLead`): the owner sees the school;
    other admissions staff their branch plus enquiries not tied to a branch. Without a branch they
    see only the enquiries not tied to a branch."""
    if user.role not in ADMISSIONS_STAFF_ROLES or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(AdmissionLead.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(AdmissionLead.branch_id.is_(None))
    return stmt.where(
        or_(AdmissionLead.branch_id == user.branch_id, AdmissionLead.branch_id.is_(None))
    )


def scope_admission_faqs(stmt: AnySelect, user: User) -> AnySelect:
    """Chat answers (any select that includes `AdmissionFaq`): the owner sees all of the school's;
    other admissions staff see the answers of their branch plus the ones for every branch."""
    if user.role not in ADMISSIONS_STAFF_ROLES or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(AdmissionFaq.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(AdmissionFaq.branch_id.is_(None))
    return stmt.where(
        or_(AdmissionFaq.branch_id == user.branch_id, AdmissionFaq.branch_id.is_(None))
    )


def scope_exams(stmt: AnySelect, model: Any, user: User) -> AnySelect:
    """Exam data (terms, subjects, exams, marks, aspects, remarks) of a model with school_id and
    branch_id. Only exam staff; the school owner sees the whole school, others their branch.
    Parents, students and accountants get nothing here (families reach results through
    `scope_students`)."""
    if user.role not in EXAM_STAFF or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(model.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(false())
    return stmt.where(model.branch_id == user.branch_id)


def scope_grading(stmt: AnySelect, user: User) -> AnySelect:
    """Grading scales are school-wide: any exam staff of the school may read them."""
    if user.role not in EXAM_STAFF or user.school_id is None:
        return stmt.where(false())
    return stmt.where(GradeScale.school_id == user.school_id)


def scope_users(stmt: AnySelect, user: User) -> AnySelect:
    if user.role == Role.SUPER_ADMIN:
        return stmt
    if user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(User.school_id == user.school_id)
    if user.branch_id is not None:
        stmt = stmt.where(User.branch_id == user.branch_id)
    return stmt


def scope_students(stmt: AnySelect, user: User) -> AnySelect:
    """Restrict a student query (any select that includes `Student`) to what `user` may see.

    Staff see their branch (school owner: whole school, super admin: everything); a parent only
    sees students with a guardian linked to them; a student only sees themself.
    """
    if user.role == Role.SUPER_ADMIN:
        return stmt
    if user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(Student.school_id == user.school_id)
    if user.role == Role.PARENT:
        return stmt.where(
            Student.id.in_(select(Guardian.student_id).where(Guardian.user_id == user.id))
        )
    if user.role == Role.STUDENT:
        return stmt.where(Student.user_id == user.id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(false())
    return stmt.where(Student.branch_id == user.branch_id)


def scope_promotion_batches(stmt: AnySelect, user: User) -> AnySelect:
    """Year-end promotion batches: the school owner sees all of the school's; branch-level staff
    see only batches that moved a student from or to their branch. Others see nothing."""
    if user.role == Role.SUPER_ADMIN or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(PromotionBatch.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(false())
    touched = exists().where(
        PromotionItem.batch_id == PromotionBatch.id,
        or_(
            PromotionItem.from_branch_id == user.branch_id,
            PromotionItem.to_branch_id == user.branch_id,
        ),
    )
    return stmt.where(touched)


def scope_holidays(stmt: AnySelect, user: User) -> AnySelect:
    """Holidays visible to `user`: school-wide ones plus their branch's (owner: all of the school).

    Users without a branch (e.g. parents) only see school-wide holidays.
    """
    if user.role == Role.SUPER_ADMIN:
        return stmt
    if user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(Holiday.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(Holiday.branch_id.is_(None))
    return stmt.where(or_(Holiday.branch_id.is_(None), Holiday.branch_id == user.branch_id))


def scope_staff_directory(stmt: AnySelect, user: User) -> AnySelect:
    """Staff directory (any select that includes `User`): the owner sees the school, the other
    directory roles their branch. A branch-level user without a branch sees nothing."""
    if user.role not in STAFF_DIRECTORY_ROLES or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(User.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(false())
    return stmt.where(User.branch_id == user.branch_id)


def scope_payroll(stmt: AnySelect, model: Any, user: User) -> AnySelect:
    """Payroll data of a model with school_id and branch_id (users too). Only payroll roles: the
    owner sees the whole school, management and accountants their branch. Everyone else gets
    nothing here (staff reach their own payslips through the staff service)."""
    if user.role not in PAYROLL_ROLES or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(model.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(false())
    return stmt.where(model.branch_id == user.branch_id)


def scope_leave_requests(stmt: AnySelect, user: User) -> AnySelect:
    """Leave requests the user may see: their own; management and headmasters also their
    branch's; the school owner the whole school. Other roles see only their own."""
    if user.school_id is None or user.role in (Role.SUPER_ADMIN, Role.PARENT, Role.STUDENT):
        return stmt.where(false())
    stmt = stmt.where(LeaveRequest.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    own = LeaveRequest.user_id == user.id
    if user.role in (Role.MANAGEMENT, Role.HEADMASTER) and user.branch_id is not None:
        return stmt.where(or_(own, LeaveRequest.branch_id == user.branch_id))
    return stmt.where(own)


def scope_certificates(stmt: AnySelect, user: User) -> AnySelect:
    """Certificates (any select that includes `Certificate`): the school owner sees the whole
    school; the other certificate staff see the certificates issued in their branch (a certificate
    keeps the branch it was issued in). Other roles, and a branch-level user without a branch, see
    nothing."""
    if user.role not in CERTIFICATE_ROLES or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(Certificate.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(false())
    return stmt.where(Certificate.branch_id == user.branch_id)


def scope_library_books(stmt: AnySelect, user: User) -> AnySelect:
    """Catalogue titles (any select that includes `LibraryBook`) for a library reader.

    Staff see their branch (owner: the school); families see the branches of their children.
    Only managers also see inactive titles. Super admins and other roles see nothing.
    """
    if user.role not in LIBRARY_READ_ROLES or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(LibraryBook.school_id == user.school_id)
    if user.role in (Role.PARENT, Role.STUDENT):
        stmt = stmt.where(LibraryBook.branch_id.in_(_family_branches(user)))
    elif user.role != Role.SCHOOL_OWNER:
        if user.branch_id is None:
            return stmt.where(false())
        stmt = stmt.where(LibraryBook.branch_id == user.branch_id)
    if user.role not in LIBRARY_MANAGE_ROLES:
        stmt = stmt.where(LibraryBook.is_active.is_(True))
    return stmt


def scope_library_manage(stmt: AnySelect, model: Any, user: User) -> AnySelect:
    """Library records (books, copies, loans) of a model with school_id and branch_id, for the
    library managers only: the owner sees the whole school, the others their branch."""
    if user.role not in LIBRARY_MANAGE_ROLES or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(model.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(false())
    return stmt.where(model.branch_id == user.branch_id)


def scope_library_own_loans(stmt: AnySelect, user: User) -> AnySelect:
    """Loans a person may see about themselves: staff their own (by user), students their own and
    parents their children's (by student). Nobody else's, not even a manager's."""
    if user.school_id is None or user.role == Role.SUPER_ADMIN:
        return stmt.where(false())
    stmt = stmt.where(LibraryLoan.school_id == user.school_id)
    if user.role in (Role.PARENT, Role.STUDENT):
        return stmt.where(LibraryLoan.student_id.in_(scope_students(select(Student.id), user)))
    return stmt.where(LibraryLoan.user_id == user.id)


def scope_alerts(stmt: AnySelect, user: User) -> AnySelect:
    """In-app alerts (any select that includes `NotificationLog`): only the user's own inbox."""
    if user.school_id is None:
        return stmt.where(false())
    return stmt.where(
        NotificationLog.school_id == user.school_id,
        NotificationLog.recipient_user_id == user.id,
    )


def scope_automation_log(stmt: AnySelect, user: User) -> AnySelect:
    """Delivery log of the alerts (any select that includes `NotificationLog`). The owner sees the
    school; management and headmasters see alerts about their branch's students only."""
    if user.role not in AUTOMATION_ROLES or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(NotificationLog.school_id == user.school_id)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    if user.branch_id is None:
        return stmt.where(false())
    return stmt.where(NotificationLog.branch_id == user.branch_id)


def notice_manager_clause(user: User) -> Any:
    """SQL condition: `user` administers the notice (owner, or branch management/headmaster)."""
    if user.role == Role.SCHOOL_OWNER:
        return Notice.school_id == user.school_id
    if user.role in (Role.MANAGEMENT, Role.HEADMASTER) and user.branch_id is not None:
        return Notice.branch_id == user.branch_id
    return Notice.id.is_(None)  # never true


def scope_notices(
    stmt: AnySelect, user: User, today: date, *, only_active: bool = False
) -> AnySelect:
    """Restrict a notice query to what `user` may see.

    Expired notices are hidden unless the user wrote them or administers them
    (`only_active=True` hides them for everyone, e.g. for unread counts).
    """
    if user.role == Role.SUPER_ADMIN or user.school_id is None:
        return stmt.where(false())
    stmt = stmt.where(Notice.school_id == user.school_id)
    live = or_(Notice.expires_on.is_(None), Notice.expires_on >= today)
    if only_active:
        stmt = stmt.where(live)
    if user.role == Role.SCHOOL_OWNER:
        return stmt
    school_wide = Notice.target_type == TargetType.SCHOOL
    if user.role in (Role.PARENT, Role.STUDENT):
        active = Student.status == StudentStatus.ACTIVE
        children = scope_students(select(Student.id), user).where(active)
        child_branches = scope_students(select(Student.branch_id), user).where(active)
        placements = (
            select(Enrollment.class_id, Enrollment.section_id)
            .join(AcademicYear, AcademicYear.id == Enrollment.academic_year_id)
            .where(
                AcademicYear.school_id == user.school_id,
                AcademicYear.is_current.is_(True),
                Enrollment.student_id.in_(children),
            )
            .subquery()
        )
        visible = or_(
            school_wide,
            and_(Notice.target_type == TargetType.BRANCH, Notice.branch_id.in_(child_branches)),
            and_(
                Notice.target_type == TargetType.CLASS,
                Notice.class_id.in_(select(placements.c.class_id)),
            ),
            and_(
                Notice.target_type == TargetType.SECTION,
                Notice.section_id.in_(
                    select(placements.c.section_id).where(placements.c.section_id.is_not(None))
                ),
            ),
        )
        return stmt.where(visible, live)  # parents and students never see expired notices
    if user.branch_id is None:
        visible = school_wide
    else:
        visible = or_(school_wide, Notice.branch_id == user.branch_id)
    stmt = stmt.where(visible)
    if not only_active:
        stmt = stmt.where(or_(live, Notice.created_by == user.id, notice_manager_clause(user)))
    return stmt
