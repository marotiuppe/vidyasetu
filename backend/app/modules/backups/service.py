"""Whole-database backup: export, encrypt, upload, prune. Platform level only."""

import asyncio
import gzip
import json
import logging
import tempfile
from datetime import timedelta
from pathlib import Path
from typing import IO, Any

from boto3.exceptions import Boto3Error
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import status
from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.base import Base, as_utc, utcnow
from app.db.session import SessionLocal, engine
from app.modules.audit import service as audit
from app.modules.backups import archive, storage
from app.modules.backups.models import BackupRun
from app.modules.backups.schemas import BackupRunOut, BackupStatus
from app.modules.settings import service as settings_service
from app.modules.users.models import User

logger = logging.getLogger("app.backups")

# History of the backups themselves is not school data and is left out of the file.
SKIPPED_TABLES = frozenset({"backup_runs"})
# Under 24 hours, so a wake-up at the same time each day always finds the backup due.
EVERY = timedelta(hours=20)
# A run older than this was cut off (restart or crash) and no longer blocks a new one.
STALE_AFTER = timedelta(hours=1)
CHECK_EVERY_SECONDS = 3600
FIRST_CHECK_SECONDS = 60

_lock = asyncio.Lock()
_tasks: set[asyncio.Task[None]] = set()


async def is_enabled(db: AsyncSession) -> bool:
    return await settings_service.get_bool(db, "backup.enabled")


def _table_names(conn: Connection) -> set[str]:
    return set(inspect(conn).get_table_names())


async def export(out: IO[bytes], passphrase: str) -> int:
    """Write every table to `out` from one consistent snapshot; returns the number of rows."""
    tables = [t for t in Base.metadata.sorted_tables if t.name not in SKIPPED_TABLES]
    writer = archive.EncryptingWriter(out, passphrase)
    count = 0
    async with engine.connect() as conn:
        if conn.dialect.name == "postgresql":
            conn = await conn.execution_options(isolation_level="REPEATABLE READ")
        # Tables the app did not create (a host's sample table, say) are not part of the backup.
        unknown = await conn.run_sync(_table_names)
        unknown -= {t.name for t in Base.metadata.sorted_tables} | {"alembic_version"}
        if unknown:
            logger.warning("tables left out of the backup: %d", len(unknown))
        revision = await conn.scalar(text("SELECT version_num FROM alembic_version"))
        with gzip.GzipFile(fileobj=writer, mode="wb") as zipped:

            def put(line: dict[str, Any]) -> None:
                zipped.write(json.dumps(line, ensure_ascii=False).encode() + b"\n")

            put({"format": archive.FORMAT, "revision": revision, "at": utcnow().isoformat()})
            for table in tables:
                result = await conn.stream(select(table).execution_options(yield_per=200))
                async for row in result:
                    pairs = zip(table.c, row, strict=True)
                    values = {c.name: archive.encode(c, v) for c, v in pairs}
                    put({"t": table.name, "r": values})
                    count += 1
            put({"end": count})
    writer.close()
    return count


def _failure_text(exc: Exception) -> str:
    """A short reason that cannot carry personal data or secrets (database errors quote rows)."""
    if isinstance(exc, ClientError):
        return f"Storage refused the request ({exc.response.get('Error', {}).get('Code', '?')})"
    if isinstance(exc, Boto3Error):
        return "Upload to the storage failed; check the bucket name and the key"
    if isinstance(exc, BotoCoreError):
        return f"Could not reach the storage ({type(exc).__name__})"
    return f"Backup failed ({type(exc).__name__})"


async def _claim(trigger: str, user_id: int | None) -> int | None:
    """Record a new running backup, unless one is already under way."""
    async with _lock, SessionLocal() as db:
        running = await db.scalars(select(BackupRun).where(BackupRun.status == "running"))
        for run in running:
            if utcnow() - as_utc(run.started_at) < STALE_AFTER:
                return None
            run.status, run.error, run.finished_at = "failed", "Interrupted", utcnow()
        new = BackupRun(trigger=trigger, triggered_by=user_id)
        db.add(new)
        await db.commit()
        return new.id


async def _run(run_id: int) -> None:
    passphrase = get_settings().backup_encryption_key or ""
    started = utcnow()
    key = f"{storage.PREFIX}vidyasetu-{started:%Y%m%dT%H%M%SZ}.vsbk"
    result: dict[str, Any] = {"status": "ok", "object_key": key}
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "backup.vsbk"
            with path.open("wb") as out:
                result["rows"] = await export(out, passphrase)
            result["size_bytes"] = path.stat().st_size
            await asyncio.to_thread(storage.upload, str(path), key)
    except Exception as exc:
        logger.error("backup failed: %s", type(exc).__name__)
        result = {"status": "failed", "error": _failure_text(exc)}
    else:
        try:
            await asyncio.to_thread(storage.prune, key)
        except Exception as exc:  # the backup itself is safe
            logger.warning("old backups not removed: %s", type(exc).__name__)

    async with SessionLocal() as db:
        run = await db.get(BackupRun, run_id)
        if run is None:
            return
        for name, value in result.items():
            setattr(run, name, value)
        run.finished_at = utcnow()
        actor = await db.get(User, run.triggered_by) if run.triggered_by else None
        await audit.record(
            db, actor, "backup.run", "backup", run.id, outcome=run.status,
            detail={"trigger": run.trigger, "size_bytes": run.size_bytes},
        )
        await db.commit()


async def run_if_due() -> None:
    if storage.missing_settings():
        return
    async with SessionLocal() as db:
        if not await is_enabled(db):
            return
        last = await db.scalar(
            select(BackupRun.started_at)
            .where(BackupRun.status == "ok")
            .order_by(BackupRun.started_at.desc())
            .limit(1)
        )
    if last is not None and utcnow() - as_utc(last) < EVERY:
        return
    run_id = await _claim("schedule", None)
    if run_id is not None:
        await _run(run_id)


async def scheduler() -> None:
    """Runs while the app is awake; a sleeping free host needs a daily request to wake it."""
    await asyncio.sleep(FIRST_CHECK_SECONDS)
    while True:
        try:
            await run_if_due()
        except Exception as exc:
            logger.error("backup check failed: %s", type(exc).__name__)
        await asyncio.sleep(CHECK_EVERY_SECONDS)


async def start_manual(db: AsyncSession, user: User) -> None:
    if storage.missing_settings():
        raise ApiError(
            status.HTTP_409_CONFLICT, "Backup storage is not set up", "backup_not_configured"
        )
    if not await is_enabled(db):
        raise ApiError(status.HTTP_409_CONFLICT, "Backups are switched off", "backup_disabled")
    user_id = user.id
    # Nothing is pending in this session; ending its transaction lets the claim write (SQLite).
    await db.commit()
    run_id = await _claim("manual", user_id)
    if run_id is None:
        raise ApiError(status.HTTP_409_CONFLICT, "A backup is already running", "backup_running")
    task = asyncio.create_task(_run(run_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def get_status(db: AsyncSession) -> BackupStatus:
    missing = storage.missing_settings()
    runs = [
        BackupRunOut.model_validate(run)
        for run in await db.scalars(select(BackupRun).order_by(BackupRun.id.desc()).limit(10))
    ]
    last_ok = await db.scalar(
        select(BackupRun).where(BackupRun.status == "ok").order_by(BackupRun.id.desc()).limit(1)
    )
    running = any(
        r.status == "running" and utcnow() - as_utc(r.started_at) < STALE_AFTER for r in runs
    )
    return BackupStatus(
        configured=not missing,
        missing=missing,
        enabled=await is_enabled(db),
        running=running,
        retention_days=get_settings().backup_retention_days,
        last_success=BackupRunOut.model_validate(last_ok) if last_ok else None,
        runs=runs,
    )
