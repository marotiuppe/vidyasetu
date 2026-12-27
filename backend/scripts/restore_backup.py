"""Load a backup file into an empty database. See docs/compliance/backup-restore.md.

    uv run python scripts/restore_backup.py FILE --database-url URL

The key is read from BACKUP_ENCRYPTION_KEY. The target must be empty and already migrated
(`alembic upgrade REVISION`, the revision is printed when it does not match).
"""

import argparse
import asyncio
import gzip
import io
import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class _Chunks(io.RawIOBase):
    def __init__(self, chunks: Iterator[bytes]) -> None:
        super().__init__()
        self._chunks, self._left = chunks, b""

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        while not self._left:
            chunk = next(self._chunks, None)
            if chunk is None:
                return 0
            self._left = chunk
        size = min(len(buffer), len(self._left))
        buffer[:size], self._left = self._left[:size], self._left[size:]
        return size


async def restore(path: Path, passphrase: str) -> None:
    from sqlalchemy import func, select, text

    from app import main as _models  # noqa: F401  (loads every table)
    from app.db.base import Base
    from app.db.session import engine
    from app.modules.backups import archive

    tables = Base.metadata.tables
    with path.open("rb") as source:
        lines = gzip.GzipFile(fileobj=_Chunks(archive.decrypt_chunks(source, passphrase)))
        header = json.loads(lines.readline())
        if header.get("format") != archive.FORMAT:
            raise SystemExit("This backup format is not supported by this version")

        # One transaction: either the whole backup is loaded or nothing changes.
        async with engine.begin() as conn:
            revision = await conn.scalar(text("SELECT version_num FROM alembic_version"))
            if revision != header["revision"]:
                raise SystemExit(f"Migrate the target to revision {header['revision']} first")
            if await conn.scalar(select(func.count()).select_from(tables["users"])):
                raise SystemExit("The target database is not empty; nothing was changed")
            # Rows that migrations create themselves would clash with the backup's rows.
            for table in reversed(Base.metadata.sorted_tables):
                if await conn.scalar(select(func.count()).select_from(table)):
                    await conn.execute(table.delete())

            name, batch, count, total = "", [], 0, None

            async def flush() -> None:
                if batch:
                    await conn.execute(tables[name].insert(), batch)
                    batch.clear()

            for raw in lines:
                line = json.loads(raw)
                if "end" in line:
                    total = line["end"]
                    break
                if line["t"] != name or len(batch) >= 200:
                    await flush()
                    name = line["t"]
                table = tables[name]
                batch.append({k: archive.decode(table.c[k], v) for k, v in line["r"].items()})
                count += 1
            await flush()
            if total != count:
                raise SystemExit("The backup is incomplete; nothing was changed")

            if conn.dialect.name == "postgresql":
                for table in Base.metadata.sorted_tables:
                    if "id" in table.c and table.c.id.primary_key:
                        await conn.execute(
                            text(
                                f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                                f"COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {table.name}"
                            )
                        )
    await engine.dispose()
    print(f"Restored {count} rows from the backup taken at {header['at']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--database-url", required=True, help="the EMPTY target database")
    args = parser.parse_args()
    passphrase = os.environ.get("BACKUP_ENCRYPTION_KEY")
    if not passphrase:
        raise SystemExit("Set BACKUP_ENCRYPTION_KEY to the key the backup was made with")
    # Set before the app is imported, so the configured database can never be the target.
    os.environ["DATABASE_URL"] = args.database_url
    try:
        asyncio.run(restore(args.file, passphrase))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
