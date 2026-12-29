# AI-Driven Cloud-Based E-Commerce Personalisation and Marketing Automation System

A student-friendly STREETLANE streetwear shop and personalisation demo. Product and customer data are synthetic. The local storefront opens directly without customer sign-in or registration screens. Production account APIs remain available.

## Current step

Steps 2–6 provide the responsive STREETLANE store, 100 fictional products across five categories, 50 demo customers, search, product pages, per-customer carts, a wishlist, mock checkout, activity tracking, recommendations, the admin dashboard, and automated email campaigns. No Firebase project is needed to run locally.

## Database and accounts

Local development still uses the existing JSON collections by default. The backend now includes SQLAlchemy models and an Alembic migration for users, products, orders/items, carts/items, wishlists, reviews, events, segments, recommendations, campaigns/logs, marketing consent, and payments. PostgreSQL is optional for local development. Before importing JSON, the migration script makes a timestamped copy under `backend/data/backups` and never removes or rewrites source JSON files.

Set `DATA_BACKEND=postgres`, `DATABASE_URL`, and `POSTGRES_PASSWORD` in the project-root `.env` to use the PostgreSQL Compose profile. `DATABASE_URL` should point at the `postgres` Compose service and use the same password as `POSTGRES_PASSWORD`. Keep both database and backend ports private; Compose does not publish the database port.

For production account authentication, configure a random `JWT_SECRET_KEY` of at least 32 characters and set `ADMIN_EMAIL` plus `ADMIN_PASSWORD` to bootstrap the first admin account. The password is stored as an Argon2 hash. Customer registration is available at `POST /api/auth/register`, login at `POST /api/auth/login`, and the current account at `GET /api/auth/me`; the current local storefront does not show customer login or registration screens. Admin API routes require a signed bearer token unless the explicitly enabled localhost development mode applies. Customer registration cannot grant an admin role. Access tokens are kept in frontend memory and are not persisted in browser storage.

Local development enables `LOCAL_ADMIN_MODE` by default, and `start.bat` explicitly enables it. Admin APIs skip JWT only when the backend sees both a loopback client address and a localhost/loopback Host. Production startup rejects this setting, and production requests always require a valid admin JWT. To start the backend manually on Windows, set `$env:LOCAL_ADMIN_MODE = 'true'` before launching Uvicorn.

To create or reset an admin in the currently configured JSON or PostgreSQL data store, run `python reset_admin.py` from the `backend` folder. The script displays the target database without showing credentials and prompts for the password without echoing it.

The existing app continues to use its JSON-compatible collection interface. PostgreSQL uses SQLAlchemy and the normalized domain schema while maintaining a compatibility collection view for current storefront and campaign modules. This supports incremental migration without breaking the current features.

### PostgreSQL setup and safe JSON import

Configure `DATA_BACKEND=postgres`, `POSTGRES_PASSWORD`, and a `DATABASE_URL` for the Compose database in `.env`. Then run:

```powershell
docker compose --profile postgres up -d postgres
docker compose --profile postgres run --rm backend alembic upgrade head
docker compose --profile postgres run --rm backend python migrate_json_to_postgres.py
docker compose --profile postgres up --build -d
```

The migration command preserves an untouched JSON backup before import. Keep the JSON files as a rollback source. To continue the existing local JSON mode, leave `DATA_BACKEND=json` and use `start.bat`.

Generate a JWT signing secret locally in PowerShell with:

```powershell
[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
```

Paste the generated output into the local `JWT_SECRET_KEY` entry in `.env`; do not put it in source code or share it.

## Requirements

- Node.js 20 or newer and npm
- Python 3.11 or newer
- Optional: Docker Desktop for the container run

## Local setup

From this project folder, create a local environment file:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Start the API in one terminal:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python seed_data.py
uvicorn app.main:app --reload
```

The seed command creates 100 products, 50 customers, view/cart/purchase history, and open carts for abandoned-cart demos. It stops if those local collections already contain data. Use `python seed_data.py --force` when you intentionally want to replace them. This also replaces existing local activity and carts.

Start the frontend in a second terminal:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open <http://localhost:5173> for the shop or <http://localhost:5173/admin> for the admin dashboard. The API health endpoint is <http://localhost:8000/api/health>.

On Windows, start both services with `start.bat` from this project folder. It enables authentication-free admin access only for local loopback requests, uses the existing backend virtual environment, and opens separate terminal windows for the API and frontend. Open `/` to use the store directly or `/admin` to open the dashboard without a sign-in page.

When starting Uvicorn manually for local development, explicitly enable the same local-only mode in that terminal:

```powershell
$env:LOCAL_ADMIN_MODE = 'true'
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

For a production deployment, leave `LOCAL_ADMIN_MODE=false`, configure the JWT and admin credentials above, and serve the app over HTTPS. The `/admin` page then keeps its admin sign-in flow and admin APIs require the resulting JWT.

## Step 6: automated email campaigns

Email campaign settings are read from the project root `.env` file. Create and edit it locally:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Use these settings for preview-only testing (the default):

```dotenv
GMAIL_ADDRESS=
GMAIL_APP_PASSWORD=
TEST_EMAIL=you@example.com
CAMPAIGN_TEST_MODE=true
CAMPAIGN_SCHEDULE_HOURS=24
CAMPAIGN_ABANDONED_HOURS=24
CAMPAIGN_INACTIVE_DAYS=30
```

Replace `TEST_EMAIL` with an inbox you control. With `GMAIL_ADDRESS` or `GMAIL_APP_PASSWORD` missing, **Run now** builds a personalized preview in the dashboard and records it in the send log; it does not attempt delivery. With both Gmail settings configured while test mode is `true`, every campaign message goes only to `TEST_EMAIL`, never to a sample customer's address. Outside test mode, an automated campaign skips recipients without explicit email marketing consent. A customer is marked as sent after successful delivery and is skipped on later runs for that campaign.

For Gmail delivery, turn on 2-Step Verification for the Google account and create an App Password. Set `GMAIL_ADDRESS` to that account and put the generated 16-character App Password in `GMAIL_APP_PASSWORD` in `.env` (grouping spaces are accepted). The app connects to Gmail SMTP on port 587 with STARTTLS and certificate verification. Keep `CAMPAIGN_TEST_MODE=true` while checking delivery; campaign runs then route only to `TEST_EMAIL`. Keep the App Password in `.env`; never paste it into chat or source files. Google's [App Password help](https://support.google.com/accounts/answer/185833) explains eligibility and setup.

The existing **Send to TEST_EMAIL** button still sends only to the configured inbox. To manually send one test message to a client Gmail address, open `/admin`, enter the address, and click **Send Test Email**. The backend validates the Gmail address, requires `CAMPAIGN_TEST_MODE=true` and admin authorization (JWT in production; the loopback-only local mode when explicitly enabled), and sends exactly one message to that address through the configured Gmail SMTP account. The manual-send route also checks the local admin page Origin. Docker ports are bound to loopback; keep this project local until deployment-specific authentication and HTTPS are configured.

Restart the backend after changing `.env` (close and reopen `start.bat`, or restart `uvicorn`). The scheduled campaigns and both **Run now** buttons use the same Gmail settings.

The backend schedules both campaigns every `CAMPAIGN_SCHEDULE_HOURS` (24 by default), starting one full interval after backend startup. Abandoned carts need no update for `CAMPAIGN_ABANDONED_HOURS`; inactive customers use `CAMPAIGN_INACTIVE_DAYS`. Open `/admin` and use each campaign's **Run now** button for a manual run. Campaign logs are stored in the local JSON data directory. Run backend checks with:

```powershell
cd backend
python -m unittest discover -s tests -v
```

## Product photos

Place category photos in `frontend/public/images/categories/` using `sneakers-1.jpg` through `sneakers-4.jpg`, `hoodies-1.jpg` through `hoodies-4.jpg`, `tshirts-1.jpg` through `tshirts-4.jpg`, `caps-1.jpg` through `caps-4.jpg`, and `bags-1.jpg` through `bags-4.jpg`. Product cards, detail pages, and cart rows cycle through those four category photos. Optional product-specific photos in `frontend/public/images/products/` named by product ID (for example, `p001.jpg`) take priority and fall back to the category photo if missing. Category tiles show all four category photos.

## Data storage

The backend selects its provider through `DATA_BACKEND`. The local default is `json`; seeded products, customers, events, and carts are stored under `backend/data` (ignored by Git). Small fallback examples live in `backend/sample_data`. Opening a product detail logs a view; adding to cart and placing a demo order log their matching events for the selected customer. The `DataStore` protocol in `backend/app/data_store.py` is the boundary for a future Firestore implementation. The browser never connects directly to Firebase.

## Recommendations

The recommender uses product name, category, subcategory, and tags for content matching. It turns that text into TF-IDF vectors and compares products with cosine similarity. It also builds a customer-by-product table from activity: views count as 1, cart adds as 2, and purchases as 3. Item similarity in that table supplies the collaborative score. The final score uses 48% content similarity, 47% collaborative similarity, and 5% overall popularity. Products a customer has purchased are left out. A customer with no activity gets the most popular products. Each card says whether it matched a related product or is often explored with one.

To compare two seeded customers in PowerShell, with the backend running:

```powershell
$first = Invoke-RestMethod http://localhost:8000/api/recommendations/customer-01
$second = Invoke-RestMethod http://localhost:8000/api/recommendations/customer-11
$first | Select-Object id, name, reason
$second | Select-Object id, name, reason
Compare-Object ($first.id) ($second.id)
```

The last command lists product IDs that differ. These customers belong to different seeded interest groups. To see the new-customer fallback, request an ID with no event history:

```powershell
Invoke-RestMethod http://localhost:8000/api/recommendations/new-customer-check | Select-Object id, name, reason
```

Those five products come from the overall popularity ranking and have the reason `Popular with shoppers`.

## RFM and customer segments

RFM means **Recency**, **Frequency**, and **Monetary value**. Recency is days since the last purchase, frequency is the number of orders, and monetary value is total spend. Customers with no purchase show `No purchase`; 365 days is used for their recency value while clustering.

The admin page scales these three values and runs K-Means with four clusters. K-Means groups customers with similar RFM values. The dashboard orders the cluster averages by recent activity, order frequency, and spend, then gives them plain names: Loyal regulars, Steady shoppers, Occasional shoppers, and At risk or inactive. The page also shows the last seven days of sales, top products, and open carts that have been idle for at least 24 hours.

## Docker

With Docker Desktop running, from the project folder:

```powershell
docker compose up --build
```

Open <http://localhost:5173>. Stop with `Ctrl+C`, then run `docker compose down`.

## Production deployment preparation

AWS deployment is being prepared in phases. See [DEPLOYMENT.md](DEPLOYMENT.md) for the production Compose, Nginx, PostgreSQL migration, backup, restore, TLS, update, and rollback procedures. See [AWS_DEPLOYMENT_CHECKLIST.md](AWS_DEPLOYMENT_CHECKLIST.md) for the launch gates. This repository does not create AWS resources; public launch still needs AWS account access, a selected region, a domain, an approved budget, and a production customer account UI. Never put credentials in source control. `.env`, `.env.production`, service account key files, local JSON data, generated certificates, database backups, and build output are ignored by Git.

For the Docker-free Render + Netlify deployment preparation, see [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) and [NETLIFY_DEPLOYMENT.md](NETLIFY_DEPLOYMENT.md). `render.yaml` defines the Render FastAPI web service and Render PostgreSQL database; `netlify.toml` defines the Vite frontend build. Neither file creates resources or deploys services. Keep provider credentials in the provider dashboards.

See [DEPLOYMENT_CHECKLIST.md](DEPLOYMENT_CHECKLIST.md) for pre-deploy, deploy, post-deploy, rollback, and security gates. See [BACKUP_RESTORE.md](BACKUP_RESTORE.md) for database backup and restore procedures.

Cloudflare Workers were evaluated and are not the application runtime: the bundle and pandas/scikit-learn/SQLAlchemy stack exceed Cloudflare Worker limits. Cloudflare may optionally remain as DNS/CDN infrastructure only.
