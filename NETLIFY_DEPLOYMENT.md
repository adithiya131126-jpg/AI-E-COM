# STREETLANE on Netlify (frontend)

The React/Vite storefront is deployed to Netlify and calls the Render backend API. No Netlify site, domain, or paid resource is created by these files; deployment is a manual step in the Netlify dashboard.

## Netlify settings (`netlify.toml`)

- Base directory: `frontend`
- Build command: `npm ci && npm run build`
- Publish directory: `dist`
- Node version: `22` (build verified locally with Node 24)
- SPA fallback: `/*` rewrites to `/index.html` with status 200, so `/admin` and client-side routes work after refresh.
- Security headers on `/*`: `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, `Permissions-Policy`, `Strict-Transport-Security`.
- Cache headers: `no-cache` for `/index.html`; `public, max-age=31536000, immutable` for `/assets/*`.

## Frontend API URL

The storefront reads `import.meta.env.VITE_API_URL` and prefixes API calls with it (`frontend/src/StreetlaneStore.jsx:3`). Set `VITE_API_URL` in the Netlify site's production environment variables to the Render API origin, without a trailing slash, e.g.:

```
https://streetlane-api.onrender.com
```

Do not hardcode `localhost` URLs in production. `VITE_API_URL` is public (not a secret) and must not contain backend credentials. A Netlify deploy preview has a different origin and is intentionally not accepted by production CORS unless the allowed production origin is explicitly changed.

## Local preview

```powershell
$env:VITE_API_URL = 'http://localhost:8000'
Push-Location .\frontend
npm.cmd run dev
Pop-Location
Remove-Item Env:VITE_API_URL
```

## Local checks

```powershell
Push-Location .\frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
Pop-Location
```

The build output is `frontend\dist`. Netlify runs the same build from the `frontend` base directory.

## Backend dependency

The frontend requires the Render API to be reachable and its `CORS_ORIGINS` to include this Netlify origin. Set `NETLIFY_SITE_URL` and `CORS_ORIGINS` on the Render API to the exact Netlify production origin.