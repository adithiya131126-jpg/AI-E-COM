import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app.recommendations import (
    evaluate_recommendations,
    frequently_bought_together,
    recency_weighted_event_strength,
)


class RecommendationTests(unittest.TestCase):
    def test_recency_weighting_gives_recent_events_more_influence(self):
        now = datetime(2026, 12, 28, tzinfo=timezone.utc)
        recent = {"event_type": "view", "timestamp": now.isoformat()}
        old = {"event_type": "view", "timestamp": (now - timedelta(days=180)).isoformat()}

        self.assertEqual(recency_weighted_event_strength(recent, now), 1.0)
        self.assertAlmostEqual(recency_weighted_event_strength(old, now), 0.25)

    def test_frequently_bought_together_uses_order_ids_and_excludes_unknown_products(self):
        products = [{"id": "p1", "name": "A"}, {"id": "p2", "name": "B"}, {"id": "p3", "name": "C"}]
        events = [
            {"event_type": "purchase", "order_id": "o1", "product_id": "p1"},
            {"event_type": "purchase", "order_id": "o1", "product_id": "p2"},
            {"event_type": "purchase", "order_id": "o1", "product_id": "missing"},
            {"event_type": "purchase", "order_id": "o2", "product_id": "p1"},
            {"event_type": "purchase", "order_id": "o2", "product_id": "p3"},
        ]

        result = frequently_bought_together("p1", products, events)

        self.assertEqual([item["id"] for item in result], ["p2", "p3"])
        self.assertEqual(result[0]["reason"], "Purchased together in 1 orders")

    def test_temporal_evaluation_excludes_events_after_the_held_out_purchase(self):
        products = [{"id": f"p{i}", "name": f"Product {i}", "category": "Demo", "tags": []} for i in range(1, 5)]
        events = [
            {"id": "a-first", "customer_id": "a", "product_id": "p1", "event_type": "purchase", "timestamp": "2026-01-01T00:00:00Z"},
            {"id": "a-heldout", "customer_id": "a", "product_id": "p2", "event_type": "purchase", "timestamp": "2026-01-02T00:00:00Z"},
            {"id": "b-future", "customer_id": "b", "product_id": "p3", "event_type": "purchase", "timestamp": "2026-01-03T00:00:00Z"},
            {"id": "a-future-view", "customer_id": "a", "product_id": "p4", "event_type": "view", "timestamp": "2026-01-04T00:00:00Z"},
        ]
        seen_training_ids = []

        def recommend(_customer_id, _products, training, limit):
            seen_training_ids.extend(event["id"] for event in training)
            return []

        with patch("app.recommendations.recommend_products", side_effect=recommend), patch(
            "app.recommendations._popular_recommendations", return_value=[],
        ):
            result = evaluate_recommendations(products, events, cutoff=5)

        self.assertEqual(seen_training_ids, ["a-first"])
        self.assertEqual(result["customers_evaluated"], 1)
        self.assertEqual(result["method"], "temporal last-purchase holdout")
        self.assertEqual(result["hybrid"]["recall@5"], 0.0)

    def test_evaluation_returns_none_metrics_when_purchase_history_is_insufficient(self):
        result = evaluate_recommendations([{"id": "p1"}], [], cutoff=5)
        self.assertEqual(result["customers_evaluated"], 0)
        self.assertIsNone(result["hybrid"]["precision@5"])
        self.assertIsNone(result["popularity"]["ndcg@5"])


if __name__ == "__main__":
    unittest.main()
