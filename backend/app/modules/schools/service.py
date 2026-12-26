"""School helpers: logo storage, image normalisation and logo_url computation."""

import io
import warnings
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, Request, status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.password_policy import enforce_password
from app.core.security import hash_password
from app.db.base import utcnow
from app.modules.audit import service as audit
from app.modules.auth.service import revoke_user_sessions
from app.modules.schools.models import School, SchoolLogo
from app.modules.schools.schemas import SchoolOut
from app.modules.settings import service as settings_service
from app.modules.users.models import Role, User

MAX_UPLOAD_BYTES = 1_000_000
MAX_SOURCE_PIXELS = 4000  # per side
LOGO_BOX = 512
ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp"}
_FORMATS = ["PNG", "JPEG", "WEBP"]


def _invalid() -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid image")


def normalise_logo(raw: bytes) -> bytes:
    """Decode untrusted bytes and re-encode as a metadata-free RGBA PNG within 512x512."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            probe = Image.open(io.BytesIO(raw), formats=_FORMATS)
            width, height = probe.size
            if width < 1 or height < 1:
                raise _invalid()
            if width > MAX_SOURCE_PIXELS or height > MAX_SOURCE_PIXELS:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Image too large (max {MAX_SOURCE_PIXELS}x{MAX_SOURCE_PIXELS} pixels)",
                )
            probe.verify()
            frame = Image.open(io.BytesIO(raw), formats=_FORMATS)
            frame.seek(0)  # first frame only
            frame.load()
            rgba = ImageOps.exif_transpose(frame).convert("RGBA")
            rgba.thumbnail((LOGO_BOX, LOGO_BOX), Image.Resampling.LANCZOS)  # never upscales
            out = io.BytesIO()
            rgba.save(out, format="PNG", optimize=True)  # no metadata is carried over
            return out.getvalue()
    except HTTPException:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        SyntaxError,
        ValueError,
        EOFError,
    ):
        raise _invalid() from None


async def read_capped_body(request: Request) -> bytes:
    """Read the request body, refusing anything over the cap without trusting Content-Length."""
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE, detail="Logo must be at most 1 MB"
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)  # SQLite drops tzinfo


def logo_url(school_id: int, updated_at: datetime) -> str:
    return f"/api/v1/schools/{school_id}/logo?v={int(_aware(updated_at).timestamp())}"


async def logo_versions(db: AsyncSession, ids: Iterable[int]) -> dict[int, datetime]:
    """One query: school_id -> logo updated_at for the schools that have a logo."""
    id_list = list(ids)
    if not id_list:
        return {}
    rows = await db.execute(
        select(SchoolLogo.school_id, SchoolLogo.updated_at).where(SchoolLogo.school_id.in_(id_list))
    )
    return {sid: ts for sid, ts in rows}


async def schools_out(db: AsyncSession, schools: Iterable[School]) -> list[SchoolOut]:
    items = list(schools)
    versions = await logo_versions(db, (s.id for s in items))
    lockouts = await settings_service.school_lockouts(db, (s.id for s in items))
    result = []
    for s in items:
        out = SchoolOut.model_validate(s)
        # The legacy school columns are no longer read; the settings table is the source.
        out.login_max_attempts, out.login_lockout_minutes = lockouts[s.id]
        if s.id in versions:
            out.logo_url = logo_url(s.id, versions[s.id])
        result.append(out)
    return result


_LOCKOUT_FIELDS = {
    "login_max_attempts": "security.login_max_attempts",
    "login_lockout_minutes": "security.login_lockout_minutes",
}


async def apply_school_update(
    db: AsyncSession, actor: User, school: School, changes: dict[str, Any]
) -> None:
    """Apply a school update; lockout values are stored as settings (validated against limits)."""
    for field, key in _LOCKOUT_FIELDS.items():
        if field in changes:
            await settings_service.set_school_value(db, actor, school.id, key, changes.pop(field))
    if "is_active" in changes:
        active = bool(changes["is_active"])
        await audit.record(
            db, actor, "school.activated" if active else "school.deactivated", "school", school.id,
            school_id=school.id, branch_id=None,
        )
    rest = sorted(k for k in changes if k != "is_active")
    if rest:
        await audit.record(
            db, actor, "school.updated", "school", school.id,
            detail={"changed": ",".join(rest)}, school_id=school.id, branch_id=None,
        )
    for field, value in changes.items():
        setattr(school, field, value)
    await db.commit()


async def school_out(db: AsyncSession, school: School) -> SchoolOut:
    return (await schools_out(db, [school]))[0]


def can_manage_logo(user: User, school_id: int) -> bool:
    return user.role == Role.SUPER_ADMIN or (
        user.role == Role.SCHOOL_OWNER and user.school_id == school_id
    )


async def set_logo(db: AsyncSession, actor: User, school_id: int, png: bytes) -> None:
    logo = await db.get(SchoolLogo, school_id)
    if logo is None:
        db.add(SchoolLogo(school_id=school_id, content_type="image/png", data=png))
    else:
        logo.data = png
        logo.content_type = "image/png"
        logo.updated_at = utcnow()
    await audit.record(
        db, actor, "school.logo_uploaded", "school", school_id, school_id=school_id, branch_id=None
    )
    await db.commit()


async def delete_logo(db: AsyncSession, actor: User, school_id: int) -> None:
    logo = await db.get(SchoolLogo, school_id)
    if logo is not None:
        await db.delete(logo)
        await audit.record(
            db, actor, "school.logo_deleted", "school", school_id,
            school_id=school_id, branch_id=None,
        )
        await db.commit()


async def reset_passwords(
    db: AsyncSession, actor: User, school: School, new_password: str, confirm_code: str
) -> int:
    """Set one password on every account of `school`; all of them or none.

    Each account follows the school's "change password at first sign-in" setting, so for a real
    school the shared password only works once. The caller has checked the platform admin role.
    """
    if confirm_code.strip().lower() != school.code:
        raise ApiError(422, "The school code does not match", "school_code_mismatch")
    users = list(await db.scalars(select(User).where(User.school_id == school.id)))
    min_length = await settings_service.password_min_length(db, school.id)
    for user in users:
        enforce_password(
            new_password,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            min_length=min_length,
        )
    must_change = await settings_service.force_password_change(db, school.id)
    # One hash for all: the password is the same by design, and hashing it for every account
    # would take minutes on a small server.
    password_hash = hash_password(new_password)
    for user in users:
        user.password_hash = password_hash
        user.must_change_password = must_change
        user.failed_login_count = 0
        user.locked_until = None
        await revoke_user_sessions(db, user)
    await audit.record(
        db, actor, "school.passwords_reset", "school", school.id,
        detail={"accounts": len(users)}, school_id=school.id, branch_id=None,
    )
    await db.commit()
    return len(users)
