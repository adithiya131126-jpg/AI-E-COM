# STREETLANE on Render + Netlify + managed PostgreSQL

This prepares the existing React/Vite storefront, FastAPI API, and PostgreSQL schema for deployment. No Render service, PostgreSQL instance, Netlify site, domain, or paid resource is created by these files. Actual deployment is a manual step performed in the provider dashboards.

## Architecture

- Backend: Render Web Service (Python) from `backend`, running `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Database: Render PostgreSQL, connected through `DATABASE_URL`; Alembic migrations run as the pre-deploy command.
- Frontend: Netlify (React + Vite), building `frontend` and publishing `dist`, calling the Render API through `VITE_API_URL`.

## Render Blueprint (`render.yaml`)

`render.yaml` declares:
- `streetlane-db`: Render PostgreSQL, plan `free`, Postgres 16.
- `streetlane-api`: Python web service, plan `free`, rootDir `backend`, build `pip install -r requirements.txt`, pre-deploy `alembic upgrade head`, health check `/api/health`, automatic deploys off.

The API's `DATABASE_URL` is injected from `streetlane-db` via Render's `fromDatabase` reference.

Environment variables set safely in the Blueprint (non-secret defaults):
- `APP_ENV=production`
- `DATA_BACKEND=postgres`
- `LOCAL_ADMIN_MODE=false`
- `DEMO_MODE=false`
- `SYNTHETIC_DEMO_DATA=false`
- `CAMPAIGN_TEST_MODE=true`
- `ALLOW_LIVE_CAMPAIGNS=false`

Variables that must be set in the Render dashboard (`sync: false`, values never committed):
- `DATABASE_URL` — injected from the Render PostgreSQL instance; do not override unless using an external database.
- `JWT_SECRET_KEY` — random value of at least 32 characters.
- `ADMIN_EMAIL`, `ADMIN_PASSWORD`
- `NETLIFY_SITE_URL` — exact HTTPS origin of the Netlify production site.
- `CORS_ORIGINS` — exactly the same single HTTPS origin as `NETLIFY_SITE_URL`.
- `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `TEST_EMAIL` — optional Gmail SMTP for campaigns.

Generate a JWT secret locally:

```powershell
[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
```

## Free-tier limitations (important)

Render's free web service plan sleeps after inactivity and has monthly hour limits; the free PostgreSQL plan is time-limited and not a durable production database. These files use `plan: free` so no paid resource is created by the Blueprint. For a durable production deployment, choose a persistent production database plan and configure automated backups/point-in-time recovery in Render, or use a separate managed PostgreSQL provider and set `DATABASE_URL` accordingly. This repository does not create paid resources.

## Manual deployment steps

1. Push the reviewed branch to the Git provider.
2. In Render, create the PostgreSQL instance first (same region as the API). Copy its internal connection string.
3. Create the Render web service from `render.yaml`. During creation, set the `sync: false` values in the Render dashboard; set `DATABASE_URL` to the PostgreSQL internal connection string.
4. Deploy the API. Confirm the pre-deploy Alembic migration ran and `/api/health` returns healthy without authentication.
5. After the Netlify site URL is known, set `NETLIFY_SITE_URL` and `CORS_ORIGINS` on the Render API to that exact origin, then redeploy the API.
6. Connect the repository in Netlify using root-level `netlify.toml`. Set `VITE_API_URL` to the Render API origin (no trailing slash). Trigger a Netlify build.
7. Verify `/` and `/admin` on Netlify, product catalogue, search, cart, wishlist, checkout, orders, reviews, admin dashboard, analytics, and campaigns. Production admin APIs require JWT.

## Migrations

The API pre-deploy runs `alembic upgrade head`. The initial migration is forward-only and refuses a destructive automatic downgrade. Run against a staging database first:

```powershell
Set-Location backend
$env:DATA_BACKEND = 'postgres'
$env:DATABASE_URL = '<staging PostgreSQL connection string>'
python -m alembic upgrade head
```

## Optional JSON import

`backend/migrate_json_to_postgres.py` copies source JSON collections to a timestamped backup, requires an Alembic-managed schema and an empty matching collection target, imports collections, and checks stored counts. It never alters source JSON and stops if a target collection already has rows. Rehearse against a separate, empty staging database before any production import. See `BACKUP_RESTORE.md`.

## Security checklist

- `LOCAL_ADMIN_MODE`, `DEMO_MODE`, `SYNTHETIC_DEMO_DATA` are false in production.
- `JWT_SECRET_KEY` is at least 32 characters and never committed.
- Production admin APIs require JWT; `LOCAL_ADMIN_MODE` bypass is disabled.
- `CORS_ORIGINS` exactly matches `NETLIFY_SITE_URL` (HTTPS only, no `*`, no localhost).
- `CAMPAIGN_TEST_MODE=true` and `ALLOW_LIVE_CAMPAIGNS=false` by default; no real marketing email is sent until intentionally verified.
- Gmail SMTP credentials are kept in provider dashboards only.

## Rollback

Use Render deploy history to roll back the API together with the Netlify site. Database migrations must remain backward-compatible with the previous app version. Take a PostgreSQL backup before importing or changing production data.