"""Small content and event based recommendations for the demo shop."""

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
import math
from datetime import datetime, timezone

from sklearn.metrics.pairwise import cosine_similarity

EVENT_WEIGHTS = {"view": 1.0, "wishlist_add": 1.8, "add_to_cart": 2.0, "purchase": 3.0}


def popularity_scores(products: list[dict], events: list[dict]) -> dict[str, float]:
    """Count product activity, giving purchases more weight than views."""
    scores = {product["id"]: 0.0 for product in products}
    for event in events:
        weight = recency_weighted_event_strength(event)
        product_id = event.get("product_id")
        if product_id in scores:
            scores[product_id] += weight
    return scores


def popular_products(products: list[dict], events: list[dict], limit: int = 5) -> list[dict]:
    scores = popularity_scores(products, events)
    ranked = sorted(products, key=lambda product: (-scores[product["id"]], product["id"]))
    return ranked[:limit]


def recommend_products(
    customer_id: str,
    products: list[dict],
    events: list[dict],
    limit: int = 5,
) -> list[dict]:
    """Blend product-text similarity and item similarity from shared activity."""
    if not products:
        return []

    product_ids = [product["id"] for product in products]
    product_by_id = {product["id"]: product for product in products}
    history = pd.DataFrame(events)
    if history.empty or "event_type" not in history:
        return _popular_recommendations(products, events, set(), limit)

    history["strength"] = [recency_weighted_event_strength(event) for event in events]
    history = history.dropna(subset=["strength"])
    customer_history = history[history["customer_id"] == customer_id]
    if customer_history.empty:
        return _popular_recommendations(products, events, set(), limit)

    bought_ids = set(customer_history.loc[customer_history["event_type"] == "purchase", "product_id"])
    other_activity = customer_history[customer_history["event_type"] != "purchase"]
    if other_activity.empty:
        return _popular_recommendations(products, events, bought_ids, limit)

    matrix = history.pivot_table(
        index="customer_id", columns="product_id", values="strength", aggfunc="sum", fill_value=0,
    ).reindex(columns=product_ids, fill_value=0).fillna(0)
    user_vector = matrix.loc[customer_id].to_numpy(dtype=float)
    item_similarity = cosine_similarity(matrix.T)

    text_rows = [
        " ".join([
            product.get("name", ""), product.get("category", ""),
            product.get("subcategory", ""), " ".join(product.get("tags", [])),
        ])
        for product in products
    ]
    text_vectors = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit_transform(text_rows)
    content_similarity = cosine_similarity(text_vectors)

    own_history = customer_history.groupby("product_id")["strength"].sum()
    profile = [own_history.get(product_id, 0.0) for product_id in product_ids]
    content_scores = content_similarity @ profile
    if content_scores.max() > 0:
        content_scores = content_scores / content_scores.max()

    collaborative_scores = item_similarity @ user_vector
    if collaborative_scores.max() > 0:
        collaborative_scores = collaborative_scores / collaborative_scores.max()

    popular_scores = popularity_scores(products, events)
    max_popular = max(popular_scores.values(), default=0.0) or 1.0
    scored = []
    for index, product_id in enumerate(product_ids):
        if product_id in bought_ids:
            continue
        content_score = float(content_scores[index])
        collaborative_score = float(collaborative_scores[index])
        popular_score = popular_scores[product_id] / max_popular
        score = 0.48 * content_score + 0.47 * collaborative_score + 0.05 * popular_score
        scored.append((score, content_score, collaborative_score, index, product_by_id[product_id]))

    scored.sort(key=lambda row: (-row[0], row[4]["id"]))
    picks = []
    for _, content_score, collaborative_score, index, product in scored[:limit]:
        reason = _reason(index, content_score, collaborative_score, products, content_similarity, item_similarity, user_vector)
        picks.append({**product, "reason": reason})

    if len(picks) < limit:
        used = {product["id"] for product in picks} | bought_ids
        picks.extend(_popular_recommendations(products, events, used, limit - len(picks)))
    return picks


def _reason(index, content_score, collaborative_score, products, content_similarity, item_similarity, user_vector):
    if content_score >= collaborative_score and content_score > 0.05:
        related = content_similarity[index] * user_vector
        related[index] = 0
        source_index = int(related.argmax())
        if related[source_index] > 0:
            return f"Similar to {products[source_index]['name']}"
        return f"Matches your {products[index]['category']} interest"

    related = item_similarity[index] * user_vector
    related[index] = 0
    source_index = int(related.argmax())
    if related[source_index] > 0:
        return f"Often explored with {products[source_index]['name']}"
    return "Popular with shoppers"


def _popular_recommendations(products, events, excluded_ids, limit):
    picks = []
    for product in popular_products(products, events, len(products)):
        if product["id"] in excluded_ids:
            continue
        picks.append({**product, "reason": "Popular with shoppers"})
        if len(picks) == limit:
            break
    return picks


def recency_weighted_event_strength(event: dict, now: datetime | None = None) -> float:
    """Apply a 90-day half-life so recent actions influence ranking more strongly."""
    base = EVENT_WEIGHTS.get(event.get("event_type"), 0.0)
    if not base:
        return 0.0
    timestamp = event.get("timestamp")
    if not timestamp:
        return base
    try:
        occurred_at = timestamp if isinstance(timestamp, datetime) else datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
        if occurred_at.tzinfo is None:
            occurred_at = occurred_at.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        age_days = max(0.0, (current - occurred_at).total_seconds() / 86400)
        return base * math.pow(0.5, age_days / 90)
    except (TypeError, ValueError):
        return base


def frequently_bought_together(product_id: str, products: list[dict], events: list[dict], limit: int = 4) -> list[dict]:
    """Rank products purchased in the same recorded order as the requested product."""
    product_by_id = {product["id"]: product for product in products}
    if product_id not in product_by_id:
        return []
    baskets = {}
    for event in events:
        if event.get("event_type") != "purchase" or not event.get("order_id"):
            continue
        baskets.setdefault(event["order_id"], set()).add(event.get("product_id"))
    counts = {}
    for basket in baskets.values():
        if product_id not in basket:
            continue
        for candidate_id in basket:
            if candidate_id and candidate_id != product_id and candidate_id in product_by_id:
                counts[candidate_id] = counts.get(candidate_id, 0) + 1
    return [
        {**product_by_id[candidate_id], "reason": f"Purchased together in {count} orders"}
        for candidate_id, count in sorted(counts.items(), key=lambda row: (-row[1], row[0]))[:limit]
    ]


def _ranking_metrics(ranked_ids: list[str], relevant_id: str, cutoff: int) -> tuple[float, float, float]:
    top = ranked_ids[:cutoff]
    hit = 1.0 if relevant_id in top else 0.0
    precision = hit / cutoff
    recall = hit
    ndcg = 1 / math.log2(top.index(relevant_id) + 2) if hit else 0.0
    return precision, recall, ndcg


def evaluate_recommendations(products: list[dict], events: list[dict], cutoff: int = 5) -> dict:
    """Temporal held-out next-purchase evaluation against a popularity baseline."""
    if cutoff < 1:
        raise ValueError("cutoff must be at least one")
    purchases_by_customer = {}
    for event in events:
        if event.get("event_type") != "purchase" or not event.get("customer_id") or not event.get("product_id") or not event.get("timestamp"):
            continue
        try:
            occurred_at = datetime.fromisoformat(str(event["timestamp"]).replace("Z", "+00:00"))
            if occurred_at.tzinfo is None:
                occurred_at = occurred_at.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        purchases_by_customer.setdefault(event["customer_id"], []).append((occurred_at, event))

    scores = {"hybrid": [], "popularity": []}
    for customer_id, history in purchases_by_customer.items():
        history.sort(key=lambda row: row[0])
        if len(history) < 2:
            continue
        held_out_at, held_out = history[-1]
        relevant_id = held_out["product_id"]
        training = []
        for event in events:
            timestamp = event.get("timestamp")
            if not timestamp:
                continue
            try:
                occurred_at = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
                if occurred_at.tzinfo is None:
                    occurred_at = occurred_at.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if occurred_at < held_out_at:
                training.append(event)
        hybrid = recommend_products(customer_id, products, training, limit=cutoff)
        baseline = _popular_recommendations(products, training, set(), cutoff)
        scores["hybrid"].append(_ranking_metrics([row["id"] for row in hybrid], relevant_id, cutoff))
        scores["popularity"].append(_ranking_metrics([row["id"] for row in baseline], relevant_id, cutoff))

    def average(rows, index):
        return round(sum(row[index] for row in rows) / len(rows), 4) if rows else None

    result = {"cutoff": cutoff, "customers_evaluated": len(scores["hybrid"]), "method": "temporal last-purchase holdout"}
    for name, values in scores.items():
        result[name] = {
            f"precision@{cutoff}": average(values, 0),
            f"recall@{cutoff}": average(values, 1),
            f"ndcg@{cutoff}": average(values, 2),
        }
    return result
