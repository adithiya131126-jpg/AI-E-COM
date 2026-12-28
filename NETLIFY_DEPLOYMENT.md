# Netlify + Render + managed PostgreSQL deployment

This prepares the existing React/Vite and FastAPI app for a later, manually approved deployment. No site, Render service, PostgreSQL instance, domain, or paid resource has been created. The actual project-root `.env`, local JSON data, and SQLite files have not been changed.

## Deployment files

- `netlify.toml` sets the Vite base directory to `frontend`, builds with `npm ci && npm run build`, publishes `dist`, and sends SPA routes such as `/admin` to `index.html`.
- `render.yaml` defines a Python web service from `backend`, installs `requirements.txt`, runs Alembic before deployments, starts Uvicorn, and health-checks `/api/health`. Automatic deploys are off.
- Render secrets are marked `sync: false`; put their values only in the Render dashboard. No database is provisioned by `render.yaml`; connect a separately selected managed PostgreSQL service through `DATABASE_URL`.

## Settings you will need

| Host | Setting | Value to provide later |
| --- | --- | --- |
| Netlify | Build settings | Already in `netlify.toml`: base `frontend`, build `npm ci && npm run build`, publish `dist` |
| Netlify | `VITE_API_URL` | HTTPS origin of your Render API, without a trailing slash |
| Render | `DATABASE_URL` | Managed PostgreSQL connection string from the provider. Standard `postgres://` and `postgresql://` URLs are normalized to the installed psycopg 3 driver. |
| Render | `JWT_SECRET_KEY` | A fresh random value of at least 32 characters |
| Render | `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Production admin login credentials |
| Render | `NETLIFY_SITE_URL` | Exact HTTPS Netlify production origin, for example `https://<your-site>.netlify.app` |
| Render | `CORS_ORIGINS` | The exact same origin as `NETLIFY_SITE_URL`, with no trailing slash and no other origins |
| Render | `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `TEST_EMAIL` | Optional SMTP settings kept in Render environment; do not put values in this repository |

The Render service also sets `APP_ENV=production`, `DATA_BACKEND=postgres`, `DEMO_MODE=false`, `SYNTHETIC_DEMO_DATA=false`, and `LOCAL_ADMIN_MODE=false`. Startup validation fails if these production security settings are inconsistent. Campaign test mode is true and live campaigns are disabled in the Blueprint. Checkout remains a demo and does not collect payment.

Use the same region for the Render API and its managed PostgreSQL service when the provider offers a private/internal database URL. Choose a persistent production database plan and configure its automated backups/point-in-time recovery in the provider dashboard. `render.yaml` intentionally does not create a database because doing so may create a paid resource.

## Local checks from Windows PowerShell

From the project root, these commands do not deploy anything:

```powershell
Push-Location .\frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
Pop-Location

Push-Location .\backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Pop-Location
```

The frontend output should be `frontend\dist`. Netlify runs the same build from the `frontend` base directory. To prepare a preview locally, set the API URL for that shell before starting Vite:

```powershell
$env:VITE_API_URL = 'http://localhost:8000'
Push-Location .\frontend
npm.cmd run dev
Pop-Location
Remove-Item Env:VITE_API_URL
```

For Netlify, connect the repository in the Netlify dashboard and select this root-level `netlify.toml`. Add `VITE_API_URL` under the site's production environment variables using the Render service origin. It is a public URL, not a secret. A Netlify deploy preview has a different origin and is intentionally not accepted by production CORS unless you explicitly change the allowed production origin.

## Render and managed PostgreSQL setup

1. Review `render.yaml`; its `starter` web plan is paid when provisioned. This repository change does not provision it. Select the region and plan deliberately when you later create the service.
2. Create or select a persistent managed PostgreSQL service separately. Copy its connection string directly from its provider dashboard into Render's `DATABASE_URL` setting. Never paste it into source, this document, or chat.
3. Create the Render web service from the repository Blueprint. Render prompts for `sync: false` values during initial creation. Set `NETLIFY_SITE_URL` and `CORS_ORIGINS` to the identical production Netlify origin. Set the JWT and admin credentials through Render's environment settings.
4. The Blueprint's `preDeployCommand` runs `alembic upgrade head`. It creates/updates the schema before a deployment starts. The initial migration refuses a destructive downgrade.
5. Set `VITE_API_URL` in Netlify to the resulting Render HTTPS service origin, trigger a Netlify build manually, then verify the Netlify storefront and `/admin` after the Render health endpoint is healthy.

The project has not been connected to either host, and the Render Blueprint has not been validated by Render. The real managed PostgreSQL schema migration and API health check must be verified after credentials and services are configured.

## Existing JSON data

The existing import command is `backend/migrate_json_to_postgres.py`. It first copies all top-level `*.json` collections into a timestamped backup directory, reads/imports them in dependency order, and leaves source JSON files unchanged. It supports the existing collections including customers, users, products/inventory, events, carts, orders, campaign logs, wishlists, reviews, and consent data when those files exist. The migration script does not import the auxiliary `events.json.corrupt-backup` file because it is not a JSON collection filename ending in `.json`.

Do not run a production import until the data has a separate verified backup and a staging rehearsal. A provider's internal database URL may not be reachable from a Windows workstation; use a provider-supported secure path or a one-off import job with the JSON source staged privately. Do not put source customer files in a public Netlify site or Git repository. Reconcile collection counts, products/inventory, orders/items, reviews, users, and FK references in staging before choosing the production cutover.

## Backups and recovery

Enable provider-managed automated backups and point-in-time recovery before accepting real data. For an additional manual backup from a trusted workstation with PostgreSQL client tools installed, set the database connection values in the current PowerShell process from your approved password manager/provider console (do not include the password in the command text or share it), then run:

```powershell
New-Item -ItemType Directory -Path .\backups -Force | Out-Null
$backupFile = '.\backups\streetlane-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.dump'
pg_dump --format=custom --no-owner --file $backupFile --host $env:PGHOST --port $env:PGPORT --username $env:PGUSER --dbname $env:PGDATABASE
if ($LASTEXITCODE -ne 0) { throw 'pg_dump failed; do not use this backup.' }
Get-FileHash -Algorithm SHA256 $backupFile
```

`PGPASSWORD` can be supplied as a protected process environment variable if your provider requires it. Do not type it as a `pg_dump` argument. Restrict and encrypt the backup file; the repository ignores `backups/`.

Restore only to a separate empty recovery database first, never over the source or production database:

```powershell
pg_restore --exit-on-error --no-owner --host $env:PGHOST --port $env:PGPORT --username $env:PGUSER --dbname $env:PGDATABASE $backupFile
if ($LASTEXITCODE -ne 0) { throw 'Restore failed; keep the source database untouched.' }
```

Verify row counts and application behavior against that recovery database. Production restore and rollback should use the provider's recovery workflow after a restore rehearsal.

## Security and launch checks

- Admin APIs require JWT role authentication; local admin bypass is disabled in production.
- The allowed CORS list must contain exactly `NETLIFY_SITE_URL`; no wildcard, localhost, or preview origin is accepted.
- Never commit `.env.production`, connection strings, admin passwords, JWT keys, or Gmail credentials. `.gitignore` already excludes production env files.
- Keep `CAMPAIGN_TEST_MODE=true` and `ALLOW_LIVE_CAMPAIGNS=false` until a controlled SMTP test is verified.
- Verify Render `/api/health`, admin login, authenticated dashboard endpoints, customer ownership checks, and a controlled test email before public use.
- No real payment gateway is configured; keep checkout labeled as demo.

## References

- Netlify documents `netlify.toml` build configuration and base/publish paths in its [build configuration guide](https://docs.netlify.com/build/configure-builds/overview/) and SPA fallbacks in its [page-not-found guide](https://docs.netlify.com/resources/troubleshooting/page-not-found-error-guide/).
- Render documents Python web services, health checks, Blueprint environment variables, `sync: false`, and deploy behavior in its [Blueprint reference](https://render.com/docs/blueprint-spec), [health checks guide](https://render.com/docs/health-checks), and [environment variables guide](https://render.com/docs/configure-environment-variables).
