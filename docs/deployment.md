# Deploying to Render

Status: **prepared, not deployed.** `render.yaml` has not been applied on Render. A production start was rehearsed on a developer machine (see the end).

## What it creates

| Resource | Plan in `render.yaml` | Price (USD per month) |
|---|---|---|
| Web service `sms` (API and web app) | `0.5c-512mb` | 7.00 |
| PostgreSQL `sms-db` | `0.1c-256mb` | 6.00 |
| Database disk, 5 GB at 0.30 per GB | | 1.50 |
| Workspace | Hobby | 0.00 |
| **Total** | | **about 14.50** |

Prices were read from <https://render.com/pricing> on 2026-12-26; check them again. These are the smallest paid sizes. Watch memory and response times once a school uses it.

The region is Singapore, the closest Render region to India. **It cannot be changed later.** Render has no Indian region, so data and logs are stored outside India. Confirm that the school accepts this (see the CERT-In note in `roadmap.md`).

## Before you start

- A Render account with a payment method.
- The legal details for the public pages (operator name and address, grievance officer, contact emails).
- A password manager for the two keys below.
- A strong, unique password for the first platform admin.

## Steps

1. In Render: **New → Blueprint**, then pick this repository. Check the plans and region before confirming: confirming starts billing and the first deploy.
2. Fill in the values it asks for:
   - `TRUSTED_HOSTS`: a JSON list of host names, for example `["sms.onrender.com"]`. Use the name Render shows for the service.
   - `FIRST_SUPERADMIN_EMAIL` and `FIRST_SUPERADMIN_PASSWORD`.
3. Wait for the build, the migration step and the health check.
4. Copy `SECRET_KEY` and `SETTINGS_ENCRYPTION_KEY` from the service's Environment page into the password manager. They are **not** in any database backup.
5. Sign in as the platform admin, change the password and set up two-factor sign-in.
6. Delete `FIRST_SUPERADMIN_PASSWORD` and `FIRST_SUPERADMIN_EMAIL` from the Environment page.
7. Add the legal variables listed in `.env.example` (`OPERATOR_*`, `GRIEVANCE_*`, `SECURITY_CONTACT_EMAIL`, `PRIVACY_CONTACT_EMAIL`, `HOSTING_REGION`, `POLICY_EFFECTIVE_DATE`).
8. Create the school and its branches.

### Custom domain

Add it under the service's Settings, then add it to `TRUSTED_HOSTS`, keeping the `onrender.com` name: `["sms.example.com","sms.onrender.com"]`. Render's health check uses the custom domain once it is verified, so a missing entry marks the service unhealthy.

## Updates

Pushing to the repository does not deploy. Use **Manual Deploy** on the service. Migrations run first; if one fails, the old version keeps running.

## Backups

- Point-in-time recovery comes with the paid database: past 3 days on the Hobby workspace, 7 days on Pro (25 USD per month). A restore creates a new database.
- Exports made from the database's Recovery page are kept for 7 days.
- For anything longer, take your own dumps and store them encrypted, outside the repository. External connections are blocked (`ipAllowList: []`); add your own IP address for the dump and remove it afterwards.
- **Before real student data is entered**, restore one Render backup and repeat the drill in `compliance/backup-restore.md`.

## Still open before real use

- No automated copy of the database outside Render.
- No database row-level security yet (roadmap phase 12).
- Email, SMS and payments are off until their variables or settings are filled in. There is no "forgot password".
- Have the privacy policy, terms and consent wording reviewed by a lawyer.
- Known advisory: Pillow 13.0.0, CVE-2026-137940 (crash through `ImageMath` divide). The app does not use `ImageMath`. Upgrade when a fixed release is out.

## Rehearsal, 2026-12-26

On a developer machine, with production settings and made-up keys: migrations `0001` to `0020` applied to an empty PostgreSQL 18 database, the app started, the health check, web app and first platform admin sign-in worked, and the API docs were hidden. Not covered: Render's build, its PostgreSQL version and its proxy.
