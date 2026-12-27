# Deploying

Status: **prepared, not deployed.** `render.yaml` sets up a free demo and has not been applied on Render.

## Free demo

| Part | Where | Price |
|---|---|---|
| API and web app | Render, free web service, Singapore | 0 |
| PostgreSQL | Neon, free plan, Singapore | 0 |

**Use made-up data only.** A free setup is for showing the product, not for a real school's records.

Limits to know (read from <https://render.com/docs/free> and <https://neon.com/pricing> on 2026-12-26; check again):

- The web service sleeps after 15 minutes without visitors and takes about a minute to wake. Open the site a few minutes before a demo.
- It has 0.1 CPU, so it is slower than a paid service, sign-in especially.
- Render allows 750 free hours per workspace each month.
- Neon gives 1 GB of storage and a monthly compute allowance, and keeps only 6 hours of history.
- Render says free services are not for production use.
- Do not use Render's own free database: it expires 30 days after it is created.

### Steps

1. In Neon: create a project in **AWS Asia Pacific (Singapore)**. Copy its connection string with connection pooling **off**.
2. In Render: **New → Blueprint**, then pick this repository. Check that the plan is Free before confirming.
3. Fill in the values it asks for:
   - `DATABASE_URL`: the Neon connection string, as copied.
   - `TRUSTED_HOSTS`: a JSON list of host names, for example `["sms.onrender.com"]`. Render may add letters to the name (for example `sms-ab12.onrender.com`), which you only see after creating the service. Then correct this value on the **Environment** page and deploy: until you do, every request, including the health check, gets `400 Bad Request` and the first deploy fails.
   - `FIRST_SUPERADMIN_EMAIL` and `FIRST_SUPERADMIN_PASSWORD` (a strong, unique password: the site is public).
4. Wait for the build and the health check. The database tables are created when the app starts.
5. Copy `SECRET_KEY` and `SETTINGS_ENCRYPTION_KEY` from the service's Environment page into a password manager.
6. Sign in as the platform admin, change the password and set up two-factor sign-in.
7. Delete `FIRST_SUPERADMIN_PASSWORD` and `FIRST_SUPERADMIN_EMAIL` from the Environment page.
8. Fill the demo with a made-up school, from your own computer (Python 3.12 or later, nothing to install):

   ```bash
   cd backend
   python scripts/demo_data.py --url https://your-service.onrender.com
   ```

   It asks for the platform admin's email, password and two-factor code, then for the password the demo accounts will share (press Enter for a random one). It takes a few minutes (longer on the free plan) and prints the demo sign-ins. **A random password is shown only once, so save it.**

   It creates "Suryodaya Demo School": two branches, six classes, 48 students, staff, two weeks of attendance, fees with payments and dues, a timetable, homework, published exam results, notices, leave, payroll, library loans, enquiries and a certificate. For this school only, it switches off the forced password change and the owner's two-factor sign-in, so that visitors go straight to the screens.

   To change the password of every account of a school later, sign in as the platform admin and use **Schools → Reset passwords**.

   If it stops partway, or to refresh stale dates before a later demo, run it again with another code, for example `--code demo2`.

   **A demo for a particular school:** add `--profile path/to/profile.json` to use that school's name, logo, branches, classes, subjects and published staff names, with its own `code`. Each school is a separate tenant in the same installation, so no build, deployment or new database is needed. In Claude Code, `/school-demo` followed by the school's name and website or map link researches the school and writes the profile. Keep profiles outside the repository.

Pushing to the repository does not deploy. Use **Manual Deploy** on the service.

A change to `render.yaml` itself is different: Render syncs Blueprint changes automatically, and a new plan in that file can start billing. To stop that, turn off **Auto Sync** in the Blueprint's settings.

## Before a real school uses it

Move to paid plans. Costs were read from <https://render.com/pricing> on 2026-12-26.

| Resource | Plan | Price (USD per month) |
|---|---|---|
| Web service | `0.5c-512mb` | 7.00 |
| Render PostgreSQL | `0.1c-256mb` | 6.00 |
| Database disk, 5 GB at 0.30 per GB | | 1.50 |
| **Total** (Hobby workspace) | | **about 14.50** |

1. In `render.yaml`, add the database:

   ```yaml
   databases:
     - name: sms-db
       plan: 0.1c-256mb
       region: singapore
       diskSizeGB: 5
       ipAllowList: []
   ```

2. On the web service, set `plan: 0.5c-512mb`, take `alembic upgrade head` out of `startCommand` into `preDeployCommand: cd backend && uv run --no-sync alembic upgrade head`, and give `DATABASE_URL` `fromDatabase: { name: sms-db, property: connectionString }`.
3. Start with an empty database. Do not carry demo data over.
4. Add the legal variables listed in `.env.example` (`OPERATOR_*`, `GRIEVANCE_*`, `SECURITY_CONTACT_EMAIL`, `PRIVACY_CONTACT_EMAIL`, `HOSTING_REGION`, `POLICY_EFFECTIVE_DATE`).
5. Confirm that the school accepts data stored outside India: Render has no Indian region (see the CERT-In note in `roadmap.md`).
6. **Before real student data is entered**, restore one backup and repeat the drill in `compliance/backup-restore.md`. Point-in-time recovery covers 3 days on the Hobby workspace, 7 days on Pro (25 USD per month).

A custom domain is added under the service's Settings and also in `TRUSTED_HOSTS`, keeping the `onrender.com` name.

## Still open before real use

- Automatic encrypted backups exist but are off until the storage variables are set and a platform admin switches them on; see `compliance/backup-restore.md`.
- No database row-level security yet (roadmap phase 12).
- Email, SMS and payments are off until their variables or settings are filled in. There is no "forgot password".
- Have the privacy policy, terms and consent wording reviewed by a lawyer.
- Known advisory: Pillow 13.0.0, CVE-2026-137940 (crash through `ImageMath` divide). The app does not use `ImageMath`. Upgrade when a fixed release is out.

## Rehearsal, 2026-12-26

On a developer machine, with production settings and made-up keys: migrations `0001` to `0020` applied to an empty PostgreSQL 18 database, the app started, the health check, web app and first platform admin sign-in worked, and the API docs were hidden. Not covered: Render's build, its PostgreSQL version and its proxy.
