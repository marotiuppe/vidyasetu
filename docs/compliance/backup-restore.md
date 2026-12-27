# Backup and restore procedure (draft)

Status: **local drill passed on 2026-12-26** (see [Drill record](#drill-record)). The hosting provider's own backups have not been tested; repeat the drill with one of them before real student data is entered.

## Automatic backups in the app

Off by default. A platform admin switches them on under Settings, platform level, "Automatic backups". The same page shows the last backup, recent runs and "Back up now". The file holds **every school**, so no school role can see or start a backup, and the app offers no download or restore.

About once a day the app exports all tables from one snapshot, compresses and encrypts them (AES-256-GCM) and uploads the file to S3-compatible storage. Files older than `BACKUP_RETENTION_DAYS` (30) are removed; the newest is always kept.

### Set up with Backblaze B2
1. Create a **private** bucket. In its lifecycle settings choose "Keep only the last version", otherwise removed files are only hidden and stay stored.
2. Create an application key limited to that bucket, with read and write access.
3. On the server set `BACKUP_S3_ENDPOINT` (`https://s3.<region>.backblazeb2.com`, shown on the bucket), `BACKUP_S3_BUCKET`, `BACKUP_S3_KEY_ID`, `BACKUP_S3_SECRET` and `BACKUP_ENCRYPTION_KEY` (at least 32 random characters).
4. Save `BACKUP_ENCRYPTION_KEY` in a password manager. **Without it no backup can be restored.**
5. On a sleeping free host, set the GitHub repository variable `APP_URL` so `.github/workflows/wake.yml` wakes the app daily. GitHub pauses scheduled workflows after 60 days without repository activity.
6. Sign in as platform admin, switch backups on, press "Back up now", then restore that file (below). Until a restore has worked, do not count on the backups.

### Restore an app backup
1. Create an empty database and bring it to the schema of the backup: `alembic upgrade head` (the script names the revision if it differs).
2. Download the `.vsbk` file from the bucket.
3. With `BACKUP_ENCRYPTION_KEY` set, from `backend/`: `uv run python scripts/restore_backup.py FILE --database-url "$SCRATCH_URL"`. It refuses a database that already has users, and loads everything or nothing.
4. Check it as in the restore drill below. Keep the original `SECRET_KEY` and `SETTINGS_ENCRYPTION_KEY`.

Drilled on 2026-12-27 with made-up data and a local stand-in for the storage: 1,103 rows restored into PostgreSQL 18 identical to the source; a cut-off file and a wrong key were rejected. **Not yet run against Backblaze itself.**

## Backup
- Managed Postgres on the hosting provider: enable its automated backups (check the plan; use a paid plan, which has point-in-time recovery; the free demo setup is for made-up data only; see `docs/deployment.md`).
- Extra copy: `pg_dump --format=custom --no-owner "$DATABASE_URL" > sms-YYYYMMDD.dump`, stored encrypted, outside the repository, kept for the backup window in the retention schedule.
- Uploaded files (school logos) live in the database (`school_logos`), so they are included.
- Keep `SECRET_KEY` and `SETTINGS_ENCRYPTION_KEY` in a password manager, apart from the dumps. They are **not** in the database. Without the original `SETTINGS_ENCRYPTION_KEY`, saved integration secrets cannot be read and users with two-factor sign-in cannot complete it; a changed `SECRET_KEY` signs everyone out. A newly created hosting service gets new generated values, so copy the old ones across.
- Never store dumps in the repository or paste them into tickets: they contain data of minors.

## Restore drill
1. Create an empty scratch database (never the live one).
2. `pg_restore --no-owner --dbname "$SCRATCH_URL" sms-YYYYMMDD.dump`
3. Point a local backend at it (`DATABASE_URL`, with the same `SECRET_KEY` and `SETTINGS_ENCRYPTION_KEY` as the source), run `alembic current` (must equal the head) and `alembic upgrade head`.
4. Sign in, open students, a receipt PDF and the audit log; check the audit-log append-only triggers exist.
5. Record: date, dump size, restore time, problems found. Delete the scratch database.

## Drill record

**2026-12-26, about 15:00 IST: passed.** PostgreSQL 18 on a developer machine, made-up test data.

| Item | Result |
|---|---|
| Dump size | 518,422 bytes (48 tables, 1,378 rows) |
| Backup time | 0.3 s |
| Restore time | 1.4 s |
| Row counts | Identical to the source |
| Migrations | At head `0017`; `upgrade head` and `alembic check` found nothing to change |
| Append-only triggers | Present on `audit_log` and `guardian_consents`; an update of `audit_log` was rejected |
| Application | Sign-in, students list, audit log, receipt PDF and school logo worked on the restored copy |

Limits of this drill:

- The data set is tiny, so the times say nothing about recovery time with a real school's data.
- The same development keys were used; reading encrypted secrets and two-factor sign-in were not exercised.
- It tested a manual `pg_dump`, not the hosting provider's backups.

## Open points
- Switch the app backups on in production and restore one real file.
- Up to a day of changes can be lost.
- A failed backup is shown only on the settings page; nobody is notified.
- The storage region may be outside India; the school must accept that.
- Which backup window and recovery time the school accepts (see `retention-schedule.md`).
- Backups keep deleted records until the window ends; say so in the privacy policy.
