# Backup and restore procedure (draft)

Status: **local drill passed on 2026-12-26** (see [Drill record](#drill-record)). The hosting provider's own backups have not been tested; repeat the drill with one of them before real student data is entered.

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
- Schedule the backups: nothing takes them automatically yet (roadmap phase 12).
- Which backup window and recovery time the school accepts (see `retention-schedule.md`).
- Backups keep deleted records until the window ends; say so in the privacy policy.
