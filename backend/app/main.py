import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from app.core.config import get_settings
from app.core.errors import ApiError, IdentityInUse
from app.core.logging_setup import install_log_filters
from app.core.middleware import (
    BodySizeLimitMiddleware,
    ErrorBoundaryMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.schema_types import plain_message
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.modules.academics.router import router as academics_router
from app.modules.admissions.assistant_router import public_router as assistant_public_router
from app.modules.admissions.assistant_router import router as assistant_router
from app.modules.admissions.router import public_router as admissions_public_router
from app.modules.admissions.router import router as admissions_router
from app.modules.attendance.router import router as attendance_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.mfa_router import router as mfa_router
from app.modules.auth.router import router as auth_router
from app.modules.backups import service as backups
from app.modules.backups.router import router as backups_router
from app.modules.branches.router import router as branches_router
from app.modules.certificates.router import router as certificates_router
from app.modules.consent.router import router as consent_router
from app.modules.consent.router import student_router as consent_student_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.datarights.router import router as datarights_router
from app.modules.datarights.router import student_router as datarights_student_router
from app.modules.exams.entry_router import router as exams_entry_router
from app.modules.exams.results_router import router as exams_results_router
from app.modules.exams.router import router as exams_router
from app.modules.fees.receipts_router import router as fee_receipts_router
from app.modules.fees.router import router as fees_router
from app.modules.fees.tools_router import router as fees_tools_router
from app.modules.homework.router import router as homework_router
from app.modules.library.router import router as library_router
from app.modules.notices.router import router as notices_router
from app.modules.notifications import loop as notifications_loop
from app.modules.notifications.router import automation_router as notifications_automation_router
from app.modules.notifications.router import router as notifications_router
from app.modules.promotion.router import router as promotion_router
from app.modules.public.router import router as public_router
from app.modules.public.router import site_router as public_site_router
from app.modules.schools.router import router as schools_router
from app.modules.search.router import router as search_router
from app.modules.settings.router import router as settings_router
from app.modules.staff.router import router as staff_router
from app.modules.students.router import parents_router
from app.modules.students.router import router as students_router
from app.modules.timetable.router import router as timetable_router
from app.modules.users.identity import suggest_username
from app.modules.users.models import Role, User
from app.modules.users.router import router as users_router

settings = get_settings()
install_log_filters()


async def _seed_super_admin() -> None:
    """Optionally create the first platform admin from env vars (only if no users exist)."""
    if not (settings.first_superadmin_email and settings.first_superadmin_password):
        return
    async with SessionLocal() as db:
        if await db.scalar(select(User.id).limit(1)) is not None:
            return
        email = settings.first_superadmin_email.lower()
        db.add(
            User(
                username=suggest_username(email),
                email=email,
                full_name="Platform Admin",
                password_hash=hash_password(settings.first_superadmin_password),
                role=Role.SUPER_ADMIN,
            )
        )
        await db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await _seed_super_admin()
    scheduled = asyncio.create_task(backups.scheduler())
    fee_alerts = asyncio.create_task(notifications_loop.scheduler())
    try:
        yield
    finally:
        scheduled.cancel()
        fee_alerts.cancel()


app = FastAPI(
    title="School Management System",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/api/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/api/openapi.json",
)


_HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "unprocessable",
    429: "rate_limited",
}


@app.exception_handler(IdentityInUse)
async def _identity_in_use(_: Request, exc: IdentityInUse) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": exc.detail, "code": exc.code})


@app.exception_handler(ApiError)
async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
        headers=exc.headers,
    )


@app.exception_handler(StarletteHTTPException)
async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": _HTTP_CODES.get(exc.status_code, "error")},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Field errors only: the submitted values and error context are never echoed back."""
    errors = []
    for err in exc.errors():
        msg, limit = plain_message(err)
        errors.append({"loc": list(err["loc"]), "msg": msg, "type": err["type"], "limit": limit})
    return JSONResponse(
        status_code=422, content={"detail": errors, "code": "validation_error"}
    )


# Added last = outermost. Outer to inner: security headers and request id, trusted hosts,
# CORS, error boundary, body size limit, rate limit, then the routes.
app.add_middleware(RateLimitMiddleware)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(ErrorBoundaryMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_hosts)
app.add_middleware(SecurityHeadersMiddleware)

api = APIRouter(prefix="/api/v1")
api.include_router(auth_router)
api.include_router(mfa_router)
api.include_router(schools_router)
api.include_router(branches_router)
api.include_router(users_router)
api.include_router(academics_router)
api.include_router(students_router)
api.include_router(parents_router)
api.include_router(attendance_router)
api.include_router(notices_router)
api.include_router(fees_router)
api.include_router(fees_tools_router)
api.include_router(fee_receipts_router)
api.include_router(exams_router)
api.include_router(exams_entry_router)
api.include_router(exams_results_router)
api.include_router(timetable_router)
api.include_router(homework_router)
api.include_router(staff_router)
api.include_router(certificates_router)
api.include_router(library_router)
api.include_router(admissions_router)
api.include_router(admissions_public_router)
api.include_router(assistant_router)
api.include_router(assistant_public_router)
api.include_router(promotion_router)
api.include_router(search_router)
api.include_router(settings_router)
api.include_router(audit_router)
api.include_router(consent_router)
api.include_router(consent_student_router)
api.include_router(notifications_router)
api.include_router(notifications_automation_router)
api.include_router(dashboard_router)
api.include_router(datarights_router)
api.include_router(datarights_student_router)
api.include_router(public_router)
api.include_router(backups_router)
app.include_router(api)
app.include_router(public_site_router)


@app.get("/api/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}


class SPAStaticFiles(StaticFiles):
    """Serve the built Angular app; unknown non-API paths fall back to index.html."""

    async def get_response(self, path: str, scope: Scope):  # type: ignore[no-untyped-def]
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and not path.startswith("api"):
                return FileResponse(settings.frontend_dist / "index.html")
            raise


if settings.frontend_dist.is_dir():
    app.mount("/", SPAStaticFiles(directory=settings.frontend_dist, html=True), name="spa")
