"""PostgreSQL implementation of the existing collection data-store contract."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import delete, inspect, select, text
from sqlalchemy.orm import sessionmaker

from app.models import (
    CampaignLog,
    Cart,
    CartItem,
    CollectionDocument,
    CustomerEvent,
    MarketingConsent,
    Order,
    OrderItem,
    Product,
    ProductReview,
    User,
    Wishlist,
)


def as_datetime(value):
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


class SQLAlchemyDataStore:
    """Keep current app services compatible while persisting a relational mirror."""

    def __init__(self, sessions: sessionmaker):
        self.sessions = sessions
        self.engine = sessions.kw.get("bind")

    def ping(self) -> None:
        if self.engine is None:
            raise RuntimeError("PostgreSQL engine is not configured.")
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def schema_ready(self) -> bool:
        if self.engine is None:
            return False
        return inspect(self.engine).has_table("alembic_version")

    def read_collection(self, name: str) -> list[dict]:
        with self.sessions() as session:
            rows = session.scalars(
                select(CollectionDocument)
                .where(CollectionDocument.collection == name)
                .order_by(CollectionDocument.position, CollectionDocument.id)
            ).all()
            return [row.payload for row in rows]

    def write_collection(self, name: str, rows: list[dict]) -> None:
        with self.sessions.begin() as session:
            previous_rows = list(session.scalars(
                select(CollectionDocument.payload).where(CollectionDocument.collection == name)
            ).all())
            session.execute(delete(CollectionDocument).where(CollectionDocument.collection == name))
            session.add_all([
                CollectionDocument(
                    collection=name,
                    document_id=self._document_id(name, row),
                    position=index,
                    payload=row,
                )
                for index, row in enumerate(rows)
            ])
            self._mirror_domain_rows(session, name, rows, previous_rows)

    @staticmethod
    def _document_id(name: str, row: dict) -> str:
        if name == "carts":
            return f"{row.get('customer_id', '')}:{row.get('product_id', '')}"
        return str(row.get("id") or row.get("customer_id") or uuid4().hex)

    def _mirror_domain_rows(self, session, name: str, rows: list[dict], previous_rows: list[dict]) -> None:
        """Maintain queryable domain tables used by future application services."""
        if name in {"customers", "users"}:
            role = "customer" if name == "customers" else None
            for row in rows:
                user_id = str(row.get("id") or row.get("user_id") or "")
                email = str(row.get("email") or "").strip().casefold()
                if not user_id or not email:
                    continue
                user = session.get(User, user_id)
                if user is None:
                    user = User(id=user_id, email=email, name=str(row.get("name") or ""))
                    session.add(user)
                user.email = email
                user.name = str(row.get("name") or user.name)
                user.city = str(row.get("city") or "")
                user.interests = row.get("interests") or []
                user.is_inactive = bool(row.get("is_inactive", False))
                user.created_at = as_datetime(row.get("created_at")) or user.created_at
                user.last_active_at = as_datetime(row.get("last_active_at"))
                user.profile_data = row
                if role:
                    user.role = role
                elif row.get("role") in {"admin", "customer"}:
                    user.role = row["role"]
                    user.password_hash = row.get("password_hash")
        elif name == "products":
            for row in rows:
                product_id = str(row.get("id") or "")
                if not product_id:
                    continue
                product = session.get(Product, product_id)
                if product is None:
                    product = Product(id=product_id, name=str(row.get("name") or ""), category=str(row.get("category") or ""), price=row.get("price") or 0)
                    session.add(product)
                for field in ("name", "category", "subcategory", "price", "description", "tags", "image_url", "tone", "stock"):
                    if field in row:
                        setattr(product, field, row[field])
                product.product_data = row
        elif name == "events":
            for row in rows:
                event_id = str(row.get("id") or "")
                customer_id = str(row.get("customer_id") or "")
                if not event_id or not customer_id or session.get(CustomerEvent, event_id):
                    continue
                session.add(CustomerEvent(
                    id=event_id,
                    customer_id=customer_id,
                    product_id=row.get("product_id"),
                    event_type=str(row.get("event_type") or "unknown"),
                    timestamp=as_datetime(row.get("timestamp")) or datetime.now().astimezone(),
                    amount=row.get("amount"),
                    event_data=row,
                ))
        elif name == "carts":
            current_customers = {
                str(row.get("customer_id") or "") for row in [*previous_rows, *rows]
            }
            carts = session.scalars(select(Cart).where(Cart.user_id.in_(current_customers))).all() if current_customers else []
            cart_ids = [cart.id for cart in carts]
            if cart_ids:
                session.execute(delete(CartItem).where(CartItem.cart_id.in_(cart_ids)))
            carts_by_user = {cart.user_id: cart for cart in carts}
            for row in rows:
                customer_id = str(row.get("customer_id") or "")
                product_id = str(row.get("product_id") or "")
                if not customer_id or not product_id:
                    continue
                cart = carts_by_user.get(customer_id)
                if cart is None:
                    cart = Cart(user_id=customer_id)
                    session.add(cart)
                    session.flush()
                    carts_by_user[customer_id] = cart
                session.add(CartItem(
                    cart_id=cart.id,
                    product_id=product_id,
                    quantity=int(row.get("quantity") or 1),
                    added_at=as_datetime(row.get("added_at")) or datetime.now().astimezone(),
                    item_data=row,
                ))
        elif name == "campaign_logs":
            for row in rows:
                log_id = str(row.get("id") or "")
                if not log_id:
                    continue
                log = session.get(CampaignLog, log_id)
                if log is None:
                    log = CampaignLog(id=log_id, campaign_id="unknown", status="unknown")
                    session.add(log)
                log.campaign_id = str(row.get("campaign_id") or "unknown")
                log.customer_id = row.get("customer_id")
                log.recipient = str(row.get("recipient") or "")
                log.status = str(row.get("status") or "unknown")
                log.subject = str(row.get("subject") or "")
                log.detail = str(row.get("detail") or "")
                log.timestamp = as_datetime(row.get("timestamp")) or datetime.now().astimezone()
                log.test_mode = bool(row.get("test_mode", True))
                log.log_data = row
        elif name == "orders":
            for row in rows:
                order_id = str(row.get("id") or "")
                user_id = str(row.get("customer_id") or row.get("user_id") or "")
                if not order_id or not user_id:
                    continue
                order = session.get(Order, order_id)
                if order is None:
                    order = Order(id=order_id, user_id=user_id)
                    session.add(order)
                    session.flush()
                order.user_id = user_id
                order.status = str(row.get("status") or "demo_complete")
                order.currency = str(row.get("currency") or "INR")
                order.total = row.get("total") or 0
                order.subtotal = row.get("total") or 0
                order.created_at = as_datetime(row.get("created_at")) or datetime.now().astimezone()
                session.execute(delete(OrderItem).where(OrderItem.order_id == order_id))
                for item in row.get("items", []):
                    if not item.get("product_id"):
                        continue
                    session.add(OrderItem(
                        order_id=order_id,
                        product_id=item["product_id"],
                        product_name=str(item.get("product_name") or ""),
                        unit_price=item.get("unit_price") or 0,
                        quantity=int(item.get("quantity") or 1),
                    ))
        elif name == "wishlists":
            customer_ids = {
                str(row.get("customer_id") or row.get("user_id") or "")
                for row in [*previous_rows, *rows]
            }
            customer_ids.discard("")
            if customer_ids:
                session.execute(delete(Wishlist).where(Wishlist.user_id.in_(customer_ids)))
            for row in rows:
                user_id = str(row.get("customer_id") or row.get("user_id") or "")
                product_id = str(row.get("product_id") or "")
                if user_id and product_id:
                    session.add(Wishlist(user_id=user_id, product_id=product_id, created_at=as_datetime(row.get("created_at")) or datetime.now().astimezone()))
        elif name == "product_reviews":
            for row in rows:
                user_id = str(row.get("customer_id") or row.get("user_id") or "")
                product_id = str(row.get("product_id") or "")
                if not user_id or not product_id:
                    continue
                review = session.scalar(select(ProductReview).where(
                    ProductReview.user_id == user_id,
                    ProductReview.product_id == product_id,
                ))
                if review is None:
                    review = ProductReview(user_id=user_id, product_id=product_id, rating=int(row.get("rating") or 1))
                    session.add(review)
                review.rating = int(row.get("rating") or 1)
                review.title = str(row.get("title") or "")
                review.body = str(row.get("body") or "")
                review.approved = bool(row.get("approved", False))
        elif name == "marketing_consents":
            for row in rows:
                user_id = str(row.get("user_id") or "")
                channel = str(row.get("channel") or "email")
                if not user_id:
                    continue
                consent = session.scalar(select(MarketingConsent).where(
                    MarketingConsent.user_id == user_id,
                    MarketingConsent.channel == channel,
                ))
                if consent is None:
                    consent = MarketingConsent(
                        user_id=user_id,
                        channel=channel,
                        consented=bool(row.get("consented", False)),
                    )
                    session.add(consent)
                consent.user_id = user_id
                consent.channel = channel
                consent.consented = bool(row.get("consented", False))
                consent.consented_at = as_datetime(row.get("consented_at"))
                consent.source = str(row.get("source") or "registration")
