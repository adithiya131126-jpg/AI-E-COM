# Cloudflare Pages + Render Deployment Guide

## Architecture

- **Frontend**: Cloudflare Pages (React/Vite SPA)
- **Backend**: Render free web service (FastAPI)
- **Database**: Render PostgreSQL (free tier)
- **No paid resources required.**

## Backend — Render

### Service Settings

| Setting | Value |
|---|---|
| Root directory | `backend` |
| Runtime | Python 3.14 |
| Build command | `pip install -r requirements.txt` |
| Pre-deploy command | *(none — handled by start.sh)* |
| Start command | `sh ./start.sh` |
| Health check path | `/api/health` |

The `render.yaml` blueprint defines the service. Database URL is set manually in the Render dashboard (`DATABASE_URL` env var, `sync: false`).

### Migration-Before-Start Strategy

Render Free tier does not support `preDeployCommand`. The `start.sh` script runs `alembic upgrade head` before starting Uvicorn. If migrations fail, the service will not start.

### Required Environment Variables (Render Dashboard)

Set these in the Render service environment tab:

```
APP_ENV=production
DATA_BACKEND=postgres
DATABASE_URL=<render-postgres-internal-url>
JWT_SECRET_KEY=<32+ char random string>
ADMIN_EMAIL=<admin email>
ADMIN_PASSWORD=<strong password>
FRONTEND_SITE_URL=https://<your-project>.pages.dev
CORS_ORIGINS=https://<your-project>.pages.dev
LOCAL_ADMIN_MODE=false
DEMO_MODE=false
SYNTHETIC_DEMO_DATA=false
CAMPAIGN_TEST_MODE=true
ALLOW_LIVE_CAMPAIGNS=false
LOG_LEVEL=INFO
```

### CORS

`CORS_ORIGINS` must exactly match `FRONTEND_SITE_URL` (one origin, no trailing slash). The backend validates this in production.

## Frontend — Cloudflare Pages

### Dashboard Settings

| Setting | Value |
|---|---|
| Framework preset | Vite |
| Build command | `npm ci && npm run build` |
| Build output directory | `dist` |
| Root directory | `frontend` |

### Environment Variables (Cloudflare Pages Dashboard)

```
VITE_API_URL=https://<your-backend>.onrender.com
```

No trailing slash. This is the public backend origin.

### SPA Fallback

`frontend/public/_redirects` contains:
```
/*  /index.html  200
```
This is copied into `dist/` by Vite and ensures client-side routes (including `/admin`) work on page refresh.

### Security Headers

`frontend/public/_headers` defines security headers (X-Frame-Options, CSP-ready, HSTS, etc.).

## Post-Deploy Verification

1. Visit `https://<your-project>.pages.dev` — frontend loads.
2. Visit `https://<your-project>.pages.dev/admin` — refresh works (SPA fallback).
3. Check Render logs for migration success and Uvicorn startup.
4. `curl https://<your-backend>.onrender.com/api/health` — returns 200.
5. Admin login works; customer accounts cannot access admin.
6. Campaign test mode is on (`CAMPAIGN_TEST_MODE=true`, `ALLOW_LIVE_CAMPAIGNS=false`).

## Notes

- No Cloudflare Workers or Python backend is used.
- Cloudflare Pages free tier is sufficient for this SPA.
- Secrets are set only in Render/Cloudflare dashboards; never committed.
- `NETLIFY_SITE_URL` is still read by config.py as a deprecated alias; `FRONTEND_SITE_URL` takes precedence.
