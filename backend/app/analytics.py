"""RFM calculations and dashboard totals for the admin page."""

from datetime import datetime, timedelta, timezone
import math

import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

SEGMENT_NAMES = ["Loyal regulars", "Steady shoppers", "Occasional shoppers", "At risk or inactive"]


def build_rfm(customers: list[dict], events: list[dict], products: list[dict]) -> list[dict]:
    """Calculate recency, purchase frequency, and total spend per customer."""
    now = datetime.now(timezone.utc)
    product_prices = {product["id"]: product["price"] for product in products}
    purchases = []
    for event in events:
        if event.get("event_type") != "purchase":
            continue
        when = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
        amount = event.get("amount")
        if amount is None:
            amount = product_prices.get(event["product_id"], 0) * event.get("quantity", 1)
        purchases.append({
            "customer_id": event["customer_id"],
            "order_id": event.get("order_id") or event.get("id") or event["timestamp"],
            "purchased_at": when,
            "amount": float(amount),
        })

    purchase_frame = pd.DataFrame(purchases)
    rows = []
    for customer in customers:
        customer_purchases = purchase_frame[purchase_frame["customer_id"] == customer["id"]] if not purchase_frame.empty else pd.DataFrame()
        if customer_purchases.empty:
            recency_days, frequency, monetary = 365, 0, 0.0
        else:
            last_purchase = customer_purchases["purchased_at"].max()
            recency_days = max(0, (now - last_purchase).days)
            frequency = int(customer_purchases["order_id"].nunique())
            monetary = float(customer_purchases["amount"].sum())
        rows.append({
            "customer_id": customer["id"],
            "name": customer["name"],
            "recency_days": recency_days,
            "has_purchase": frequency > 0,
            "frequency": frequency,
            "monetary": round(monetary, 2),
        })

    return add_segments(rows)


def add_segments(rfm_rows: list[dict]) -> list[dict]:
    """Scale the RFM values, cluster them, and give each cluster a plain name."""
    if not rfm_rows:
        return []

    frame = pd.DataFrame(rfm_rows)
    if frame["frequency"].max() == 0:
        return [{**row, "segment": "No purchases yet"} for row in rfm_rows]
    features = pd.DataFrame({
        "recency": frame["recency_days"],
        "frequency": frame["frequency"].map(math.log1p),
        "monetary": frame["monetary"].map(math.log1p),
    })
    scaled = StandardScaler().fit_transform(features)
    unique_rows = len({tuple(row) for row in scaled})
    cluster_count = min(4, len(frame), unique_rows)
    labels = KMeans(n_clusters=cluster_count, random_state=42, n_init=10).fit_predict(scaled)
    frame["cluster"] = labels

    centers = pd.DataFrame(scaled, columns=["recency", "frequency", "monetary"])
    centers["cluster"] = labels
    center_rows = centers.groupby("cluster").mean()
    value_order = sorted(
        center_rows.index,
        key=lambda cluster: center_rows.loc[cluster, "frequency"] + center_rows.loc[cluster, "monetary"] - center_rows.loc[cluster, "recency"],
        reverse=True,
    )
    names = {cluster: SEGMENT_NAMES[index] for index, cluster in enumerate(value_order)}
    return [
        {**row, "segment": names[label]}
        for row, label in zip(rfm_rows, labels)
    ]


def dashboard_summary(customers: list[dict], products: list[dict], events: list[dict], carts: list[dict]) -> dict:
    rfm_rows = build_rfm(customers, events, products)
    product_by_id = {product["id"]: product for product in products}
    purchases = [event for event in events if event.get("event_type") == "purchase"]

    order_ids = set()
    orders_without_id = 0
    product_totals = {}
    for event in purchases:
        if event.get("order_id"):
            order_ids.add(event["order_id"])
        else:
            orders_without_id += 1
        product_id = event["product_id"]
        quantity = event.get("quantity", 1)
        product_totals.setdefault(product_id, {"units_sold": 0, "sales": 0.0})
        product_totals[product_id]["units_sold"] += quantity
        product_totals[product_id]["sales"] += event.get("amount", product_by_id.get(product_id, {}).get("price", 0) * quantity)

    total_sales = sum(row["monetary"] for row in rfm_rows)
    top_products = []
    for product_id, totals in product_totals.items():
        product = product_by_id.get(product_id)
        if product:
            top_products.append({**product, **totals})
    top_products.sort(key=lambda product: (-product["units_sold"], -product["sales"], product["id"]))

    today = datetime.now(timezone.utc).date()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    daily_sales = {day.isoformat(): 0.0 for day in days}
    for event in purchases:
        when = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00")).date()
        key = when.isoformat()
        if key in daily_sales:
            amount = event.get("amount", product_by_id.get(event["product_id"], {}).get("price", 0) * event.get("quantity", 1))
            daily_sales[key] += float(amount)

    now = datetime.now(timezone.utc)
    latest_cart_activity = {}
    for cart in carts:
        added_at = cart.get("added_at")
        if added_at:
            occurred_at = datetime.fromisoformat(added_at.replace("Z", "+00:00"))
            customer_id = cart["customer_id"]
            latest_cart_activity[customer_id] = max(latest_cart_activity.get(customer_id, occurred_at), occurred_at)
    abandoned_customer_ids = {
        customer_id for customer_id, occurred_at in latest_cart_activity.items()
        if (now - occurred_at).total_seconds() >= 24 * 60 * 60
    }

    segment_counts = {}
    for row in rfm_rows:
        segment_counts[row["segment"]] = segment_counts.get(row["segment"], 0) + 1

    viewers = {event.get("customer_id") for event in events if event.get("event_type") == "view" and event.get("customer_id")}
    cart_customers = {event.get("customer_id") for event in events if event.get("event_type") == "add_to_cart" and event.get("customer_id")}
    purchasers = {event.get("customer_id") for event in purchases if event.get("customer_id")}
    behavioral_funnel = {
        "viewers": len(viewers),
        "cart_customers": len(cart_customers),
        "purchasers": len(purchasers),
        "view_to_cart_customer_rate": round(len(viewers & cart_customers) / len(viewers), 4) if viewers else None,
        "cart_to_purchase_customer_rate": round(len(cart_customers & purchasers) / len(cart_customers), 4) if cart_customers else None,
        "measurement": "Distinct customer overlap; not a session-level conversion rate.",
    }

    return {
        "total_sales": round(total_sales, 2),
        "orders": len(order_ids) + orders_without_id,
        "customers": len(customers),
        "abandoned_carts": len(abandoned_customer_ids),
        "weekly_sales": [{"date": day, "sales": round(sales, 2)} for day, sales in daily_sales.items()],
        "top_products": top_products[:5],
        "segments": [{"name": name, "customers": count} for name, count in segment_counts.items()],
        "rfm": rfm_rows,
        "behavioral_funnel": behavioral_funnel,
    }
