"""Staff endpoints: directory and profiles, salary lines, leave and payroll.

Static paths (leave, payroll, payslips) are declared before `/{user_id}` so they are never read
as a user id. Scope comes from the token; ids in the path are re-checked against it in the
services (outside the reach of the caller: 404).
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.core.deps import CurrentUser, DbSession, require_roles
from app.core.tenant import PAYROLL_ROLES, STAFF_DIRECTORY_ROLES
from app.modules.attendance.service import STAFF_ROLES
from app.modules.settings.deps import require_feature
from app.modules.staff import leave_service, payroll_service, service
from app.modules.staff.models import LeaveStatus
from app.modules.staff.payslip_pdf import build_payslip_pdf
from app.modules.staff.schemas import (
    BalanceOut,
    LeaveDecisionIn,
    LeaveIn,
    LeaveOut,
    LeavePage,
    LeaveTypeIn,
    LeaveTypeOut,
    LeaveTypePatch,
    PaidIn,
    PayslipOut,
    ProfileIn,
    RunCreate,
    RunDetail,
    RunOut,
    SalaryIn,
    SalaryOut,
    StaffOut,
    StaffPage,
)
from app.modules.users.models import Role

router = APIRouter(
    prefix="/staff",
    tags=["staff"],
    dependencies=[Depends(require_feature("staff"))],
)

_directory = Depends(require_roles(*STAFF_DIRECTORY_ROLES))
_staff = Depends(require_roles(*STAFF_ROLES))
_leave_readers = Depends(require_roles(*STAFF_ROLES, Role.SCHOOL_OWNER))
_owner = Depends(require_roles(Role.SCHOOL_OWNER))
_profile_writers = Depends(require_roles(Role.SCHOOL_OWNER, Role.MANAGEMENT))
_payroll = Depends(require_roles(*PAYROLL_ROLES))
_finalisers = Depends(require_roles(Role.SCHOOL_OWNER, Role.MANAGEMENT))
_payroll_or_staff = Depends(require_roles(*STAFF_ROLES, *PAYROLL_ROLES))

Id = Annotated[int, Path(ge=1)]
OptId = Annotated[int | None, Query(ge=1)]
Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


# ---- leave types (static) ----


@router.get("/leave-types", response_model=list[LeaveTypeOut], dependencies=[_leave_readers])
async def list_leave_types(db: DbSession, actor: CurrentUser) -> list[LeaveTypeOut]:
    rows = await service.list_leave_types(db, actor)
    return [LeaveTypeOut.model_validate(r) for r in rows]


@router.post(
    "/leave-types",
    response_model=LeaveTypeOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_owner],
)
async def create_leave_type(data: LeaveTypeIn, db: DbSession, actor: CurrentUser) -> LeaveTypeOut:
    return LeaveTypeOut.model_validate(await service.create_leave_type(db, actor, data))


@router.patch("/leave-types/{leave_type_id}", response_model=LeaveTypeOut, dependencies=[_owner])
async def update_leave_type(
    leave_type_id: Id, data: LeaveTypePatch, db: DbSession, actor: CurrentUser
) -> LeaveTypeOut:
    leave_type = await service.update_leave_type(db, actor, leave_type_id, data)
    return LeaveTypeOut.model_validate(leave_type)


# ---- leave (static) ----


@router.get("/leave/balances", response_model=list[BalanceOut], dependencies=[_staff])
async def leave_balances(db: DbSession, actor: CurrentUser) -> list[BalanceOut]:
    return await leave_service.balances(db, actor)


@router.get("/leave", response_model=LeavePage, dependencies=[_leave_readers])
async def list_leave(
    db: DbSession,
    actor: CurrentUser,
    scope: Literal["mine", "approvals"] = "mine",
    status_filter: Annotated[LeaveStatus | None, Query(alias="status")] = None,
    page: Page = 1,
    page_size: PageSize = 25,
) -> LeavePage:
    return await leave_service.list_leave(
        db, actor, scope=scope, status=status_filter, page=page, page_size=page_size
    )


@router.post(
    "/leave",
    response_model=LeaveOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_staff],
)
async def apply_leave(data: LeaveIn, db: DbSession, actor: CurrentUser) -> LeaveOut:
    return await leave_service.apply_leave(db, actor, data)


@router.post("/leave/{leave_id}/approve", response_model=LeaveOut, dependencies=[_leave_readers])
async def approve_leave(
    leave_id: Id, db: DbSession, actor: CurrentUser, data: LeaveDecisionIn | None = None
) -> LeaveOut:
    note = data.note if data else None
    return await leave_service.decide(db, actor, leave_id, approve=True, note=note)


@router.post("/leave/{leave_id}/reject", response_model=LeaveOut, dependencies=[_leave_readers])
async def reject_leave(
    leave_id: Id, db: DbSession, actor: CurrentUser, data: LeaveDecisionIn | None = None
) -> LeaveOut:
    note = data.note if data else None
    return await leave_service.decide(db, actor, leave_id, approve=False, note=note)


@router.post("/leave/{leave_id}/cancel", response_model=LeaveOut, dependencies=[_leave_readers])
async def cancel_leave(leave_id: Id, db: DbSession, actor: CurrentUser) -> LeaveOut:
    return await leave_service.cancel(db, actor, leave_id)


# ---- payroll (static) ----


@router.get("/payroll/runs", response_model=list[RunOut], dependencies=[_payroll])
async def list_runs(db: DbSession, actor: CurrentUser) -> list[RunOut]:
    return await payroll_service.list_runs(db, actor)


@router.post(
    "/payroll/runs",
    response_model=RunDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_payroll],
)
async def create_run(data: RunCreate, db: DbSession, actor: CurrentUser) -> RunDetail:
    return await payroll_service.create_run(db, actor, data)


@router.get("/payroll/runs/{run_id}", response_model=RunDetail, dependencies=[_payroll])
async def get_run(run_id: Id, db: DbSession, actor: CurrentUser) -> RunDetail:
    return await payroll_service.get_run(db, actor, run_id)


@router.post("/payroll/runs/{run_id}/regenerate", response_model=RunDetail, dependencies=[_payroll])
async def regenerate_run(run_id: Id, db: DbSession, actor: CurrentUser) -> RunDetail:
    return await payroll_service.regenerate_run(db, actor, run_id)


@router.post(
    "/payroll/runs/{run_id}/finalise", response_model=RunDetail, dependencies=[_finalisers]
)
async def finalise_run(run_id: Id, db: DbSession, actor: CurrentUser) -> RunDetail:
    return await payroll_service.finalise_run(db, actor, run_id)


@router.delete(
    "/payroll/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[_payroll]
)
async def delete_run(run_id: Id, db: DbSession, actor: CurrentUser) -> Response:
    await payroll_service.delete_run(db, actor, run_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/payroll/payslips/{payslip_id}/paid", response_model=PayslipOut, dependencies=[_payroll]
)
async def mark_paid(payslip_id: Id, data: PaidIn, db: DbSession, actor: CurrentUser) -> PayslipOut:
    return await payroll_service.mark_paid(db, actor, payslip_id, data)


# ---- payslips (static) ----


@router.get("/payslips/mine", response_model=list[PayslipOut], dependencies=[_staff])
async def own_payslips(db: DbSession, actor: CurrentUser) -> list[PayslipOut]:
    return await payroll_service.own_payslips(db, actor)


@router.get("/payslips/{payslip_id}/pdf", dependencies=[_payroll_or_staff])
async def payslip_pdf(payslip_id: Id, db: DbSession, actor: CurrentUser) -> Response:
    data = await payroll_service.payslip_pdf_data(db, actor, payslip_id)
    filename = f"payslip-{data['year']}-{data['month']:02d}.pdf"
    return Response(
        content=build_payslip_pdf(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---- directory, profiles and salary (by user) ----


@router.get("", response_model=StaffPage, dependencies=[_directory])
async def list_staff(
    db: DbSession,
    actor: CurrentUser,
    q: Annotated[str | None, Query(max_length=100)] = None,
    branch_id: OptId = None,
    page: Page = 1,
    page_size: PageSize = 25,
) -> StaffPage:
    return await service.list_staff(
        db, actor, q=q, branch_id=branch_id, page=page, page_size=page_size
    )


@router.get("/{user_id}", response_model=StaffOut)
async def get_staff(user_id: Id, db: DbSession, actor: CurrentUser) -> StaffOut:
    return await service.get_staff(db, actor, user_id)


@router.put("/{user_id}/profile", response_model=StaffOut, dependencies=[_profile_writers])
async def save_profile(user_id: Id, data: ProfileIn, db: DbSession, actor: CurrentUser) -> StaffOut:
    return await service.save_profile(db, actor, user_id, data)


@router.get("/{user_id}/salary", response_model=SalaryOut)
async def get_salary(user_id: Id, db: DbSession, actor: CurrentUser) -> SalaryOut:
    return await payroll_service.get_salary(db, actor, user_id)


@router.put("/{user_id}/salary", response_model=SalaryOut, dependencies=[_payroll])
async def replace_salary(
    user_id: Id, data: SalaryIn, db: DbSession, actor: CurrentUser
) -> SalaryOut:
    return await payroll_service.replace_salary(db, actor, user_id, data)
