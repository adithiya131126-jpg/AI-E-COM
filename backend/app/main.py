"""FastAPI routes for the local sample shop."""

import json
import csv
import ipaddress
import logging
from io import StringIO
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.auth import AuthError, AuthService
from app.campaigns import CAMPAIGNS, EmailCampaignManager
from app.config import settings
from app.data_store import data_store
from app.recommendations import evaluate_recommendations, frequently_bought_together, popular_products, recommend_products
from app.analytics import dashboard_summary
from app.security import SlidingWindowRateLimiter

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO), format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("streetlane.api")
rate_limiter = SlidingWindowRateLimiter()
campaign_manager = EmailCampaignManager(settings, data_store)
auth_service = AuthService(data_store, settings.jwt_secret_key, settings.jwt_access_token_minutes)
campaign_scheduler = BackgroundScheduler(timezone=timezone.utc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_production()
    auth_service.initialize_admin(settings.admin_email, settings.admin_password)
    for campaign_id in CAMPAIGNS:
        campaign_scheduler.add_job(
            campaign_manager.run_campaign,
            trigger="interval",
            hours=settings.campaign_schedule_hours,
            start_date=datetime.now(timezone.utc) + timedelta(hours=settings.campaign_schedule_hours),
            args=[campaign_id],
            id=f"email-campaign-{campaign_id}",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
    campaign_scheduler.start()
    try:
        yield
    finally:
        if campaign_scheduler.running:
            campaign_scheduler.shutdown(wait=False)


app = FastAPI(title="AI E-Commerce Personalisation API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, error: Exception) -> JSONResponse:
    # Log only the error class and route path; never serialize request headers, bodies, or secrets.
    logger.error("Unhandled API error type=%s path=%s", type(error).__name__, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "An internal server error occurred."})

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"


def sample_rows(name: str) -> list[dict]:
    with (SAMPLE_DIR / f"{name}.json").open(encoding="utf-8") as file:
        return json.load(file)


def get_products() -> list[dict]:
    return data_store.read_collection("products") or sample_rows("products")


def get_customers() -> list[dict]:
    if settings.demo_mode:
        return data_store.read_collection("customers") or sample_rows("customers")
    return [
        {key: user.get(key) for key in ("id", "name", "email", "city", "interests", "created_at", "is_inactive", "last_active_at")}
        for user in data_store.read_collection("users") if user.get("role") == "customer"
    ]


class CartItem(BaseModel):
    customer_id: str
    product_id: str


class CustomerRequest(BaseModel):
    customer_id: str


class ManualTestEmailRequest(BaseModel):
    recipient: str


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)
    name: str = Field(min_length=1, max_length=160)
    marketing_consent: bool = False


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class CartQuantityRequest(BaseModel):
    customer_id: str
    product_id: str
    quantity: int


class WishlistRequest(BaseModel):
    customer_id: str = Field(min_length=1, max_length=80)
    product_id: str = Field(min_length=1, max_length=80)


class ProductReviewRequest(BaseModel):
    customer_id: str = Field(min_length=1, max_length=80)
    product_id: str = Field(min_length=1, max_length=80)
    rating: int = Field(ge=1, le=5)
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=3000)


class StockUpdateRequest(BaseModel):
    stock: int = Field(ge=0, le=1_000_000)


class OrderStatusRequest(BaseModel):
    status: str = Field(pattern="^(pending|confirmed|processing|shipped|delivered|cancelled|demo_complete)$")


class EventRequest(BaseModel):
    customer_id: str
    product_id: str
    event_type: str


@app.get("/api/health")
def health() -> dict[str, str]:
    """Readiness check, including a live database query for PostgreSQL deployments."""
    if settings.data_backend.lower() == "postgres":
        try:
            data_store.ping()
            if not data_store.schema_ready():
                raise RuntimeError("Alembic schema is not initialized.")
        except Exception as error:
            logger.error("Database readiness check failed type=%s", type(error).__name__)
            raise HTTPException(status_code=503, detail="Database is not ready.") from None
    return {"status": "ok", "database": "ready", "data_backend": settings.data_backend.lower()}


@app.get("/api/health/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/runtime")
def runtime_mode() -> dict[str, bool]:
    """Expose only whether the frontend should use the local demo or real accounts."""
    return {"demo_mode": settings.demo_mode}


def enforce_rate_limit(request: Request, scope: str, limit: int, window_seconds: int) -> None:
    remote = request.client.host if request.client else "unknown"
    allowed, retry_after = rate_limiter.check(f"{scope}:{remote}", limit, window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )


def limit_auth_login(request: Request) -> None:
    enforce_rate_limit(request, "auth-login", 10, 60)


def limit_auth_register(request: Request) -> None:
    enforce_rate_limit(request, "auth-register", 5, 3600)


def limit_campaign_send(request: Request) -> None:
    enforce_rate_limit(request, "campaign-send", 3, 60)


def limit_campaign_run(request: Request) -> None:
    enforce_rate_limit(request, "campaign-run", 5, 60)


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> dict:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})
    try:
        return auth_service.authenticate_token(credentials.credentials)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except AuthError as error:
        raise HTTPException(status_code=401, detail=str(error), headers={"WWW-Authenticate": "Bearer"}) from error


def require_customer(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "customer":
        raise HTTPException(status_code=403, detail="Customer permissions are required.")
    return user


def is_local_admin_request(request: Request) -> bool:
    """Only accept the auth-free development mode from a loopback client and host."""
    client_host = request.client.host if request.client else ""
    try:
        if not ipaddress.ip_address(client_host).is_loopback:
            return False
    except ValueError:
        return False

    host = (request.url.hostname or "").lower()
    return host == "localhost" or host == "127.0.0.1" or host == "::1"


def local_admin_access_enabled(request: Request) -> bool:
    """Keep the local shortcut loopback-only and impossible in production."""
    return settings.local_admin_enabled and is_local_admin_request(request)


def require_admin(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    if local_admin_access_enabled(request):
        return {"id": "local-admin", "role": "admin", "email": "Local development"}
    user = get_current_user(credentials)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin permissions are required.")
    return user


@app.get("/api/admin/access-mode")
def admin_access_mode(request: Request) -> dict[str, bool]:
    """Tell the frontend whether this request qualifies for localhost demo access."""
    return {"local_admin": local_admin_access_enabled(request)}


def get_optional_account(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> dict | None:
    if not credentials:
        if settings.demo_mode:
            return None
        raise HTTPException(status_code=401, detail="Sign in to access customer data.", headers={"WWW-Authenticate": "Bearer"})
    try:
        user = auth_service.authenticate_token(credentials.credentials)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except AuthError as error:
        raise HTTPException(status_code=401, detail=str(error), headers={"WWW-Authenticate": "Bearer"}) from error
    if user["role"] != "customer":
        raise HTTPException(status_code=403, detail="Customer permissions are required.")
    return user


def require_customer_access(customer_id: str, account: dict | None) -> None:
    if not isinstance(account, dict):
        if settings.demo_mode:
            return
        raise HTTPException(status_code=401, detail="Sign in to access customer data.")
    if account.get("role") != "customer" or account.get("id") != customer_id:
        raise HTTPException(status_code=403, detail="You can access only your own customer data.")


@app.post("/api/auth/register", status_code=201, dependencies=[Depends(limit_auth_register)])
def register(request: RegisterRequest) -> dict:
    try:
        return auth_service.register(request.email, request.password, request.name, request.marketing_consent)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except AuthError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/auth/login", dependencies=[Depends(limit_auth_login)])
def login(request: LoginRequest) -> dict:
    try:
        return auth_service.login(request.email, request.password)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except AuthError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


@app.post("/api/admin/auth/login", dependencies=[Depends(limit_auth_login)])
def admin_login(request: LoginRequest) -> dict:
    try:
        return auth_service.login_admin(request.email, request.password)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except AuthError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


@app.get("/api/auth/me")
def current_account(user: dict = Depends(get_current_user)) -> dict:
    return user


@app.get("/api/products")
def products(
    search: str = "",
    category: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    in_stock: bool = False,
) -> list[dict]:
    query = search.strip().casefold()
    if min_price is not None and min_price < 0 or max_price is not None and max_price < 0:
        raise HTTPException(status_code=422, detail="Prices must be non-negative.")
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="Minimum price cannot exceed maximum price.")
    return [
        product for product in get_products()
        if (not query or query in product["name"].casefold() or query in product["category"].casefold() or query in product.get("subcategory", "").casefold())
        and (not category or product["category"].casefold() == category.strip().casefold())
        and (min_price is None or float(product["price"]) >= min_price)
        and (max_price is None or float(product["price"]) <= max_price)
        and (not in_stock or int(product.get("stock", 0)) > 0)
    ]


@app.get("/api/products/{product_id}")
def product_detail(product_id: str) -> dict | None:
    return next((product for product in get_products() if product["id"] == product_id), None)


@app.get("/api/products/{product_id}/reviews")
def product_reviews(product_id: str) -> dict:
    if not any(product["id"] == product_id for product in get_products()):
        raise HTTPException(status_code=404, detail="Product not found.")
    rows = [row for row in data_store.read_collection("product_reviews") if row.get("product_id") == product_id and row.get("approved", False)]
    average = sum(row["rating"] for row in rows) / len(rows) if rows else None
    return {"average_rating": round(average, 2) if average is not None else None, "review_count": len(rows), "reviews": rows}


@app.post("/api/reviews", status_code=201)
def create_product_review(review: ProductReviewRequest, account: dict | None = Depends(get_optional_account)) -> dict:
    require_customer_access(review.customer_id, account)
    if not any(product["id"] == review.product_id for product in get_products()):
        raise HTTPException(status_code=404, detail="Product not found.")
    customers = {row["id"] for row in get_customers()}
    customers.update(row["id"] for row in data_store.read_collection("users") if row.get("role") == "customer")
    if review.customer_id not in customers:
        raise HTTPException(status_code=404, detail="Customer not found.")
    verified = any(
        order.get("customer_id") == review.customer_id
        and any(item.get("product_id") == review.product_id for item in order.get("items", []))
        for order in data_store.read_collection("orders")
    )
    if not verified:
        raise HTTPException(status_code=403, detail="A completed demo order for this product is required to review it.")
    rows = data_store.read_collection("product_reviews")
    if any(row.get("customer_id") == review.customer_id and row.get("product_id") == review.product_id for row in rows):
        raise HTTPException(status_code=409, detail="You have already reviewed this product.")
    entry = {
        "id": f"review-{uuid4().hex}",
        "customer_id": review.customer_id,
        "product_id": review.product_id,
        "rating": review.rating,
        "title": review.title.strip(),
        "body": review.body.strip(),
        "approved": True,
        "verified_purchase": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    rows.append(entry)
    data_store.write_collection("product_reviews", rows)
    return entry


@app.get("/api/customers")
def customers() -> list[dict]:
    if settings.demo_mode:
        return get_customers()
    # Demo-picker data is intentionally unavailable in production, where customer
    # records must be read only through authenticated, owner-scoped account routes.
    return []


@app.get("/api/recommendations/{customer_id}")
def recommendations(customer_id: str, account: dict | None = Depends(get_optional_account)) -> list[dict]:
    require_customer_access(customer_id, account)
    return recommend_products(customer_id, get_products(), data_store.read_collection("events"), limit=5)


@app.get("/api/popular")
def popular() -> list[dict]:
    return popular_products(get_products(), data_store.read_collection("events"), limit=4)


@app.get("/api/recommendations/frequently-bought-together/{product_id}")
def product_pair_recommendations(product_id: str) -> list[dict]:
    return frequently_bought_together(product_id, get_products(), data_store.read_collection("events"))


@app.get("/api/admin/summary")
def admin_summary(_user: dict = Depends(require_admin)) -> dict:
    return dashboard_summary(
        get_customers(), get_products(),
        data_store.read_collection("events"), data_store.read_collection("carts"),
    )


@app.get("/api/admin/inventory/low-stock")
def admin_low_stock(threshold: int = 5, _user: dict = Depends(require_admin)) -> list[dict]:
    if threshold < 0 or threshold > 10000:
        raise HTTPException(status_code=422, detail="Stock threshold must be between 0 and 10000.")
    return [product for product in get_products() if int(product.get("stock", 0)) <= threshold]


@app.get("/api/admin/products")
def admin_products(_user: dict = Depends(require_admin)) -> list[dict]:
    return get_products()


@app.patch("/api/admin/products/{product_id}/stock")
def update_product_stock(product_id: str, request: StockUpdateRequest, _user: dict = Depends(require_admin)) -> dict:
    rows = data_store.read_collection("products")
    product = next((row for row in rows if row.get("id") == product_id), None)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    product["stock"] = request.stock
    data_store.write_collection("products", rows)
    return {"id": product_id, "stock": request.stock}


@app.get("/api/admin/orders")
def admin_orders(_user: dict = Depends(require_admin)) -> list[dict]:
    return data_store.read_collection("orders")[::-1]


@app.patch("/api/admin/orders/{order_id}/status")
def update_order_status(order_id: str, request: OrderStatusRequest, _user: dict = Depends(require_admin)) -> dict:
    rows = data_store.read_collection("orders")
    order = next((row for row in rows if row.get("id") == order_id), None)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")
    order["status"] = request.status
    data_store.write_collection("orders", rows)
    return {"id": order_id, "status": request.status}


@app.get("/api/admin/reports/sales.csv")
def export_sales_csv(_user: dict = Depends(require_admin)) -> StreamingResponse:
    summary = dashboard_summary(get_customers(), get_products(), data_store.read_collection("events"), data_store.read_collection("carts"))
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(("date", "sales_inr"))
    for row in summary["weekly_sales"]:
        writer.writerow((row["date"], row["sales"]))
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=streetlane-weekly-sales.csv"},
    )


@app.get("/api/admin/recommendations/evaluation")
def admin_recommendation_evaluation(_user: dict = Depends(require_admin)) -> dict:
    return {
        **evaluate_recommendations(get_products(), data_store.read_collection("events"), cutoff=5),
        "data_label": "Synthetic demo data" if settings.synthetic_demo_data else "Configured customer data",
    }


@app.get("/api/admin/campaigns")
def admin_campaigns(_user: dict = Depends(require_admin)) -> dict:
    return campaign_manager.overview()


@app.post("/api/admin/campaigns/test-email", dependencies=[Depends(limit_campaign_send)])
def send_admin_test_email(_user: dict = Depends(require_admin)) -> dict:
    return campaign_manager.send_test_email()


LOCAL_ADMIN_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}


def require_local_admin_origin(origin: str | None, request: Request | None = None) -> None:
    if settings.app_env.lower() == "production" and request is not None:
        expected_origin = f"https://{request.url.netloc}"
        if request.url.scheme == "https" and origin == expected_origin:
            return
    elif origin in LOCAL_ADMIN_ORIGINS:
        return
    raise HTTPException(status_code=403, detail="Manual test email is available only from the admin dashboard origin.")


@app.post("/api/admin/campaigns/manual-test-email")
def send_manual_admin_test_email(
    body: ManualTestEmailRequest,
    http_request: Request,
    origin: str | None = Header(default=None),
    _user: dict = Depends(require_admin),
    _rate_limit: None = Depends(limit_campaign_send),
) -> dict:
    require_local_admin_origin(origin, request=http_request)
    try:
        return campaign_manager.send_manual_test_email(body.recipient)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/admin/campaigns/{campaign_id}/run", dependencies=[Depends(limit_campaign_run)])
def run_admin_campaign(campaign_id: str, _user: dict = Depends(require_admin)) -> dict:
    try:
        return campaign_manager.run_campaign(campaign_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


def log_event(customer_id: str, product_id: str, event_type: str, **extra: object) -> None:
    events = data_store.read_collection("events")
    events.append({
        "id": f"event-{uuid4().hex[:12]}",
        "customer_id": customer_id,
        "product_id": product_id,
        "event_type": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **extra,
    })
    data_store.write_collection("events", events)


@app.post("/api/events")
def create_event(event: EventRequest, account: dict | None = Depends(get_optional_account)) -> dict[str, str]:
    require_customer_access(event.customer_id, account)
    if event.event_type != "view":
        raise HTTPException(status_code=400, detail="Only product view events can be added directly")
    log_event(event.customer_id, event.product_id, event.event_type)
    return {"status": "logged"}


@app.get("/api/cart/{customer_id}")
def read_cart(customer_id: str, account: dict | None = Depends(get_optional_account)) -> list[dict]:
    require_customer_access(customer_id, account)
    rows = data_store.read_collection("carts")
    by_id = {product["id"]: product for product in get_products()}
    return [
        {**by_id[row["product_id"]], "quantity": row["quantity"]}
        for row in rows
        if row["customer_id"] == customer_id and row["product_id"] in by_id
    ]


@app.post("/api/cart/add")
def add_to_cart(item: CartItem, account: dict | None = Depends(get_optional_account)) -> list[dict]:
    require_customer_access(item.customer_id, account)
    product = next((row for row in get_products() if row["id"] == item.product_id), None)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    rows = data_store.read_collection("carts")
    row = next((entry for entry in rows if entry["customer_id"] == item.customer_id and entry["product_id"] == item.product_id), None)
    if int(product.get("stock", 0)) <= (int(row["quantity"]) if row else 0):
        raise HTTPException(status_code=409, detail="There is not enough stock for that quantity.")
    added_at = datetime.now(timezone.utc).isoformat()
    if row:
        row["quantity"] += 1
        row["added_at"] = added_at
    else:
        rows.append({"customer_id": item.customer_id, "product_id": item.product_id, "quantity": 1, "added_at": added_at})
    data_store.write_collection("carts", rows)
    log_event(item.customer_id, item.product_id, "add_to_cart")
    return read_cart(item.customer_id, account)


@app.post("/api/cart/remove")
def remove_from_cart(item: CartItem, account: dict | None = Depends(get_optional_account)) -> list[dict]:
    require_customer_access(item.customer_id, account)
    rows = data_store.read_collection("carts")
    rows = [row for row in rows if not (row["customer_id"] == item.customer_id and row["product_id"] == item.product_id)]
    data_store.write_collection("carts", rows)
    log_event(item.customer_id, item.product_id, "remove_from_cart")
    return read_cart(item.customer_id, account)


@app.post("/api/cart/update")
def update_cart_quantity(item: CartQuantityRequest, account: dict | None = Depends(get_optional_account)) -> list[dict]:
    require_customer_access(item.customer_id, account)
    if item.quantity < 1:
        raise HTTPException(status_code=400, detail="Quantity must be at least one")
    rows = data_store.read_collection("carts")
    row = next((entry for entry in rows if entry["customer_id"] == item.customer_id and entry["product_id"] == item.product_id), None)
    if not row:
        raise HTTPException(status_code=404, detail="Cart item not found")
    product = next((product for product in get_products() if product["id"] == item.product_id), None)
    if not product or item.quantity > int(product.get("stock", 0)):
        raise HTTPException(status_code=409, detail="Requested quantity exceeds available stock.")
    row["quantity"] = item.quantity
    row["added_at"] = datetime.now(timezone.utc).isoformat()
    data_store.write_collection("carts", rows)
    log_event(item.customer_id, item.product_id, "add_to_cart", quantity=item.quantity)
    return read_cart(item.customer_id, account)


@app.post("/api/checkout")
def checkout(request: CustomerRequest, account: dict | None = Depends(get_optional_account)) -> dict:
    require_customer_access(request.customer_id, account)
    cart = read_cart(request.customer_id, account)
    current_products = get_products()
    for item in cart:
        available = next((product for product in current_products if product["id"] == item["id"]), None)
        if not available or item["quantity"] > int(available.get("stock", 0)):
            raise HTTPException(status_code=409, detail=f"Stock changed for {item['name']}. Update the cart and retry.")
    total = sum(row["price"] * row["quantity"] for row in cart)
    order_id = f"demo-{uuid4().hex[:8]}"
    items = [{
        "product_id": row["id"],
        "product_name": row["name"],
        "unit_price": row["price"],
        "quantity": row["quantity"],
    } for row in cart]
    orders = data_store.read_collection("orders")
    orders.append({
        "id": order_id,
        "customer_id": request.customer_id,
        "status": "demo_complete",
        "currency": "INR",
        "total": total,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "items": items,
    })
    data_store.write_collection("orders", orders)
    products = data_store.read_collection("products")
    for item in cart:
        product = next((product for product in products if product["id"] == item["id"]), None)
        if product:
            product["stock"] = max(0, int(product.get("stock", 0)) - item["quantity"])
    data_store.write_collection("products", products)
    for row in cart:
        log_event(request.customer_id, row["id"], "purchase", quantity=row["quantity"], order_id=order_id, amount=row["price"] * row["quantity"])
    rows = data_store.read_collection("carts")
    data_store.write_collection("carts", [row for row in rows if row["customer_id"] != request.customer_id])
    return {"order_id": order_id, "total": total, "item_count": sum(row["quantity"] for row in cart)}


@app.get("/api/orders/{customer_id}")
def order_history(customer_id: str, account: dict | None = Depends(get_optional_account)) -> list[dict]:
    require_customer_access(customer_id, account)
    rows = data_store.read_collection("orders")
    return [row for row in rows if row.get("customer_id") == customer_id]


def wishlist_product_ids(customer_id: str, account: dict | None) -> list[str]:
    require_customer_access(customer_id, account)
    return [row["product_id"] for row in data_store.read_collection("wishlists") if row.get("customer_id") == customer_id]


@app.get("/api/wishlist/{customer_id}")
def read_wishlist(customer_id: str, account: dict | None = Depends(get_optional_account)) -> list[str]:
    return wishlist_product_ids(customer_id, account)


@app.post("/api/wishlist/toggle")
def toggle_wishlist(item: WishlistRequest, account: dict | None = Depends(get_optional_account)) -> dict:
    require_customer_access(item.customer_id, account)
    if not any(product["id"] == item.product_id for product in get_products()):
        raise HTTPException(status_code=404, detail="Product not found.")
    rows = data_store.read_collection("wishlists")
    saved = any(row.get("customer_id") == item.customer_id and row.get("product_id") == item.product_id for row in rows)
    if saved:
        rows = [row for row in rows if not (row.get("customer_id") == item.customer_id and row.get("product_id") == item.product_id)]
        event_type = "wishlist_remove"
    else:
        rows.append({"customer_id": item.customer_id, "product_id": item.product_id, "created_at": datetime.now(timezone.utc).isoformat()})
        event_type = "wishlist_add"
    data_store.write_collection("wishlists", rows)
    log_event(item.customer_id, item.product_id, event_type)
    return {"saved": not saved, "product_ids": wishlist_product_ids(item.customer_id, account)}
