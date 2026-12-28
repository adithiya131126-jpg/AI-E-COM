import unittest

from app.analytics import dashboard_summary


class AnalyticsTests(unittest.TestCase):
    def test_behavioral_funnel_reports_customer_overlap_without_calling_it_sessions(self):
        customers = [{"id": customer_id, "name": customer_id} for customer_id in ("a", "b", "c")]
        products = [{"id": "p1", "name": "Demo", "price": 10}]
        events = [
            {"customer_id": "a", "product_id": "p1", "event_type": "view", "timestamp": "2026-12-20T00:00:00Z"},
            {"customer_id": "a", "product_id": "p1", "event_type": "add_to_cart", "timestamp": "2026-12-20T00:01:00Z"},
            {"customer_id": "a", "product_id": "p1", "event_type": "purchase", "timestamp": "2026-12-20T00:02:00Z", "order_id": "o1"},
            {"customer_id": "b", "product_id": "p1", "event_type": "view", "timestamp": "2026-12-20T00:00:00Z"},
            {"customer_id": "c", "product_id": "p1", "event_type": "add_to_cart", "timestamp": "2026-12-20T00:01:00Z"},
            {"customer_id": "c", "product_id": "p1", "event_type": "purchase", "timestamp": "2026-12-20T00:02:00Z", "order_id": "o2"},
        ]

        summary = dashboard_summary(customers, products, events, [])

        funnel = summary["behavioral_funnel"]
        self.assertEqual(funnel["viewers"], 2)
        self.assertEqual(funnel["cart_customers"], 2)
        self.assertEqual(funnel["purchasers"], 2)
        self.assertEqual(funnel["view_to_cart_customer_rate"], 0.5)
        self.assertEqual(funnel["cart_to_purchase_customer_rate"], 1.0)
        self.assertIn("not a session-level", funnel["measurement"])


if __name__ == "__main__":
    unittest.main()
