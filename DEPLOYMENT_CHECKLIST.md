# STREETLANE deployment checklist

Render backend + Render PostgreSQL + Netlify frontend. No paid Render or Netlify resources are created by this preparation.

## Before you deploy

- [ ] Branch reviewed; backend tests pass (`pytest backend/tests`).
- [ ] Frontend tests pass (`npm test` in `frontend`).
- [ ] Frontend production build passes (`npm run build` in `frontend`).
- [ ] `render.yaml` and `netlify.toml` parse as valid YAML/TOML.
- [ ] Production configuration validation passes (construct production `Settings` with placeholders and call `validate_production()`).
- [ ] `DATABASE_URL` points to a PostgreSQL instance reachable from Render; `postgres://` and `postgresql://` are normalized to psycopg 3.
- [ ] Alembic migration rehearsed against a staging database (`alembic upgrade head`).
- [ ] `JWT_SECRET_KEY` is at least 32 characters, unique, and not committed.
- [ ] `ADMIN_EMAIL` and `ADMIN_PASSWORD` are configured; no default admin password.
- [ ] `NETLIFY_SITE_URL` and `CORS_ORIGINS` match exactly (one HTTPS origin, no trailing slash).
- [ ] `CAMPAIGN_TEST_MODE=true` and `ALLOW_LIVE_CAMPAIGNS=false`.
- [ ] `LOCAL_ADMIN_MODE=false`, `DEMO_MODE=false`, `SYNTHETIC_DEMO_DATA=false`.

## Deploy

- [ ] Create/select Render PostgreSQL (same region as API). Copy internal connection string.
- [ ] Create Render web service from `render.yaml`; set `sync: false` values in dashboard.
- [ ] Deploy API; confirm Alembic pre-deploy migration and `/api/health`.
- [ ] Connect Netlify repository with root `netlify.toml`; set `VITE_API_URL` to Render API origin.
- [ ] Set `NETLIFY_SITE_URL` and `CORS_ORIGINS` on Render API; redeploy API.
- [ ] Trigger Netlify build; verify site.

## After deploy

- [ ] `/api/health` returns healthy without authentication.
- [ ] `/api/auth/login` and `/api/auth/register` work; invalid credentials return 401; duplicates return 400.
- [ ] Product catalogue, search, filtering, recommendations, cart, wishlist, checkout, orders, reviews, and admin dashboard work.
- [ ] `/admin` and client-side routes work after page refresh (Netlify SPA fallback).
- [ ] Wishlist add/remove and cross-customer isolation work (no 401 after save).
- [ ] Campaign test mode routes mail to `TEST_EMAIL` only; no live campaigns sent.
- [ ] CORS rejects non-matching origins; unauthenticated admin access returns 401/403.

## Rollback

- [ ] Previous Render deploy available; roll back API and Netlify site together via deploy history.
- [ ] PostgreSQL backup taken before any data import or schema change.
- [ ] Migration backward-compatible with previous app version; destructive downgrade refused.