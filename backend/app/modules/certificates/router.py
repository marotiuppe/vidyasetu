"""Student certificate endpoints. Scope comes from the token; ids in the path and body are checked
against it in the service (outside the reach of the caller: 404).

`/prefill` is declared before `/{certificate_id}` so it is never read as an id. Who may issue a
transfer or leaving certificate, and who may cancel, is decided in the service (the same route
serves bonafide, which every certificate role may issue).
"""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.core.deps import CurrentUser, DbSession, require_roles
from app.core.tenant import CERTIFICATE_LEAVING_ROLES, CERTIFICATE_ROLES
from app.modules.certificates import service
from app.modules.certificates.models import CertificateType
from app.modules.certificates.pdf import build_certificate_pdf
from app.modules.certificates.schemas import (
    CertificateCancelIn,
    CertificateIn,
    CertificateOut,
    CertificatePage,
    PrefillOut,
)
from app.modules.settings.deps import require_feature

router = APIRouter(
    prefix="/certificates",
    tags=["certificates"],
    dependencies=[Depends(require_feature("extras"))],
)

_readers = Depends(require_roles(*CERTIFICATE_ROLES))
_leavers = Depends(require_roles(*CERTIFICATE_LEAVING_ROLES))

Id = Annotated[int, Path(ge=1)]
StudentId = Annotated[int, Query(ge=1)]
Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@router.get("", response_model=CertificatePage, dependencies=[_readers])
async def list_certificates(
    db: DbSession,
    actor: CurrentUser,
    q: Annotated[str | None, Query(max_length=100)] = None,
    type_filter: Annotated[CertificateType | None, Query(alias="type")] = None,
    page: Page = 1,
    page_size: PageSize = 25,
) -> CertificatePage:
    return await service.list_certificates(
        db, actor, q=q, cert_type=type_filter, page=page, page_size=page_size
    )


@router.get("/prefill", response_model=PrefillOut, dependencies=[_readers])
async def prefill(
    db: DbSession,
    actor: CurrentUser,
    student_id: StudentId,
    type_filter: Annotated[CertificateType, Query(alias="type")],
) -> PrefillOut:
    return await service.prefill(db, actor, student_id, type_filter)


@router.post(
    "",
    response_model=CertificateOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_readers],
)
async def issue_certificate(
    data: CertificateIn, db: DbSession, actor: CurrentUser
) -> CertificateOut:
    return await service.issue(db, actor, data)


@router.get("/{certificate_id}", response_model=CertificateOut, dependencies=[_readers])
async def get_certificate(certificate_id: Id, db: DbSession, actor: CurrentUser) -> CertificateOut:
    return await service.get_certificate(db, actor, certificate_id)


@router.get("/{certificate_id}/pdf", dependencies=[_readers])
async def certificate_pdf(
    certificate_id: Id,
    db: DbSession,
    actor: CurrentUser,
    duplicate: bool = False,
) -> Response:
    data = await service.pdf_data(db, actor, certificate_id, duplicate=duplicate)
    safe_serial = re.sub(r"[^A-Za-z0-9_-]", "", str(data["serial_no"]))
    return Response(
        content=build_certificate_pdf(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="certificate-{safe_serial}.pdf"'},
    )


@router.post("/{certificate_id}/cancel", response_model=CertificateOut, dependencies=[_leavers])
async def cancel_certificate(
    certificate_id: Id, data: CertificateCancelIn, db: DbSession, actor: CurrentUser
) -> CertificateOut:
    return await service.cancel(db, actor, certificate_id, data)
