# Unicorn Diamond Stock V4 — Backend (Render)
Python WSGI JSON API, Gunicorn, Psycopg 3 and managed PostgreSQL.
This version requires PostgreSQL; it does NOT use SQLite or any other database.

Deploy the CONTENTS of the `backend/` folder to a private GitHub repository root; or set Render Root Directory to `backend` if using a nested folder. Do not upload stock JSON, `.env`, credentials or backups.

Create a paid Render PostgreSQL database first, and use its Internal Database URL. Use the same Render region/workspace for the web service and database. Restrict public database access when not needed. Then create a Render Web Service, Python runtime, Starter or higher:
- Build: `pip install -r requirements.txt`
- Start: `gunicorn --preload --workers 1 --threads 4 --bind 0.0.0.0:$PORT --timeout 60 cloud:application`
- Health Check: `/health`
- Environment variables: `DATABASE_URL`, `ADMIN_PASSWORD`, `STAFF_PASSWORD`, `APP_ORIGIN`, `COOKIE_SECURE=1`.
- `APP_ORIGIN`: exact Vercel production origin, such as `https://your-project.vercel.app`, not the Render URL. Create Vercel project first if necessary. Passwords must differ and be 12–256 characters. Keep secrets in Render only. Do not use actual credentials in chat or source code.

Schema initializes automatically from `schema.sql`; no manual SQL or persistent disk needed. Tables: `users`, `sessions`, `attempts`, `state` (single JSONB stock document and revision), `audit` (previous stock snapshots + changes). This deliberately retains the small-business V3 data model; it is not a normalized purchases/usage table model. It is intended for a modest dataset and two users. For a much larger deployment, migrate to normalized tables and pagination. The audit history stores complete previous snapshots; monitor database usage. A valid newer JSON backup should be imported through the UI after deployment, not committed to code. Daily JSON backups contain stock, not passwords or audit history; use PostgreSQL backups for full recovery.

API: GET `/health` or `/api/health`, POST `/api/login`, POST `/api/logout`, GET `/api/state`, POST `/api/save`, GET `/api/audit` (admin). All authenticated stock endpoints use secure server-side sessions. POST requires JSON, X-Unicorn-Request: 1 and configured origin. Stale writes return 409 and must be re-entered. Staff cannot delete or restore or update master data; both users can see cost and edit entries. To rotate a password update its Render secret and redeploy; changed user's sessions are revoked.

Tests: `python test_rules.py` (no database dependency). `test_integration.py` requires an EMPTY disposable PostgreSQL database, installed requirements, `TEST_DATABASE_URL` and `CONFIRM_DISPOSABLE_DB=YES`. Never run it against production. It exercises real database concurrency and authentication and writes synthetic test data. In the delivered package, rules and syntax were checked; the live PostgreSQL integration test requires a PostgreSQL server and was not run here.
