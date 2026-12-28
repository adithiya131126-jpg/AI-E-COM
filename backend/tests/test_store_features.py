import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app import main


class MemoryStore:
    def __init__(self, **collections):
        self.collections = {name: list(rows) for name, rows in collections.items()}

    def read_collection(self, name):
        return [dict(row) for row in self.collections.get(name, [])]

    def write_collection(self, name, rows):
        self.collections[name] = [dict(row) for row in rows]


def sample_store():
    return MemoryStore(
        customers=[{"id": "customer-a", "name": "Demo Customer", "email": "demo@example.test"}],
        products=[
            {"id": "p1", "name": "Everyday Sneaker", "category": "Sneakers", "subcategory": "Runner", "price": 1000, "stock": 3},
            {"id": "p2", "name": "Canvas Bag", "category": "Bags", "subcategory": "Tote", "price": 500, "stock": 0},
        ],
        carts=[], events=[], orders=[], wishlists=[], campaign_logs=[],
    )


class StoreFeatureTests(unittest.TestCase):
    def test_production_does_not_publish_customer_account_directory(self):
        from unittest.mock import patch
        from app import main

        store = sample_store()
        store.write_collection("users", [{"id": "private-user", "email": "private@example.test", "role": "customer"}])
        with patch.object(main, "data_store", store), patch.object(main.settings, "demo_mode", False):
            self.assertEqual(main.customers(), [])

    def test_catalog_filters_by_category_price_query_and_stock(self):
        with patch.object(main, "data_store", sample_store()):
            result = main.products(search="runner", category="sneakers", min_price=900, max_price=1200, in_stock=True)
            self.assertEqual([row["id"] for row in result], ["p1"])
            with self.assertRaises(HTTPException) as invalid_range:
                main.products(min_price=1200, max_price=900)
        self.assertEqual(invalid_range.exception.status_code, 422)

    def test_add_to_cart_rejects_out_of_stock_and_quantity_over_inventory(self):
        store = sample_store()
        with patch.object(main, "data_store", store):
            with self.assertRaises(HTTPException) as out_of_stock:
                main.add_to_cart(main.CartItem(customer_id="customer-a", product_id="p2"))
            self.assertEqual(out_of_stock.exception.status_code, 409)

            main.add_to_cart(main.CartItem(customer_id="customer-a", product_id="p1"))
            main.add_to_cart(main.CartItem(customer_id="customer-a", product_id="p1"))
            main.add_to_cart(main.CartItem(customer_id="customer-a", product_id="p1"))
            with self.assertRaises(HTTPException) as over_inventory:
                main.add_to_cart(main.CartItem(customer_id="customer-a", product_id="p1"))
        self.assertEqual(over_inventory.exception.status_code, 409)

    def test_checkout_persists_order_reduces_stock_and_exposes_order_history(self):
        store = sample_store()
        store.write_collection("carts", [{"customer_id": "customer-a", "product_id": "p1", "quantity": 2}])
        with patch.object(main, "data_store", store):
            result = main.checkout(main.CustomerRequest(customer_id="customer-a"))
            orders = main.order_history("customer-a")

        self.assertEqual(result["total"], 2000)
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["status"], "demo_complete")
        self.assertEqual(orders[0]["items"][0]["quantity"], 2)
        self.assertEqual(store.read_collection("products")[0]["stock"], 1)
        self.assertEqual(store.read_collection("carts"), [])

    def test_checkout_rechecks_stock_before_recording_order(self):
        store = sample_store()
        store.write_collection("carts", [{"customer_id": "customer-a", "product_id": "p1", "quantity": 3}])
        products = store.read_collection("products")
        products[0]["stock"] = 1
        store.write_collection("products", products)

        with patch.object(main, "data_store", store):
            with self.assertRaises(HTTPException) as changed_stock:
                main.checkout(main.CustomerRequest(customer_id="customer-a"))

        self.assertEqual(changed_stock.exception.status_code, 409)
        self.assertEqual(store.read_collection("orders"), [])

    def test_wishlist_is_server_persisted_and_logged_as_customer_activity(self):
        store = sample_store()
        account = {"id": "customer-a", "role": "customer", "email": "demo@example.test"}
        with patch.object(main, "data_store", store), patch.object(main.settings, "demo_mode", False):
            added = main.toggle_wishlist(main.WishlistRequest(customer_id="customer-a", product_id="p1"), account)
            saved_ids = main.wishlist_product_ids("customer-a", account)
            removed = main.toggle_wishlist(main.WishlistRequest(customer_id="customer-a", product_id="p1"), account)

        self.assertTrue(added["saved"])
        self.assertEqual(saved_ids, ["p1"])
        self.assertFalse(removed["saved"])
        self.assertEqual(store.read_collection("wishlists"), [])
        self.assertEqual([event["event_type"] for event in store.read_collection("events")], ["wishlist_add", "wishlist_remove"])

    def test_verified_purchase_is_required_for_a_product_review(self):
        store = sample_store()
        review = main.ProductReviewRequest(
            customer_id="customer-a", product_id="p1", rating=5, title="Great", body="Demo review",
        )
        with patch.object(main, "data_store", store):
            with self.assertRaises(HTTPException) as not_purchased:
                main.create_product_review(review)
            store.write_collection("orders", [{
                "id": "order-a", "customer_id": "customer-a", "items": [{"product_id": "p1"}],
            }])
            created = main.create_product_review(review)
            summary = main.product_reviews("p1")
            with self.assertRaises(HTTPException) as duplicate:
                main.create_product_review(review)

        self.assertEqual(not_purchased.exception.status_code, 403)
        self.assertEqual(created["rating"], 5)
        self.assertEqual(summary["review_count"], 1)
        self.assertEqual(summary["average_rating"], 5)
        self.assertEqual(duplicate.exception.status_code, 409)

    def test_admin_low_stock_report_returns_products_at_threshold(self):
        with patch.object(main, "data_store", sample_store()):
            rows = main.admin_low_stock(3, {"role": "admin"})
        self.assertEqual([row["id"] for row in rows], ["p1", "p2"])

    def test_admin_can_update_inventory_and_order_status(self):
        store = sample_store()
        store.write_collection("orders", [{"id": "order-a", "customer_id": "customer-a", "status": "pending", "total": 10, "items": []}])
        with patch.object(main, "data_store", store):
            stock = main.update_product_stock("p1", main.StockUpdateRequest(stock=12), {"role": "admin"})
            status = main.update_order_status("order-a", main.OrderStatusRequest(status="shipped"), {"role": "admin"})

        self.assertEqual(stock["stock"], 12)
        self.assertEqual(status["status"], "shipped")
        self.assertEqual(store.read_collection("products")[0]["stock"], 12)
        self.assertEqual(store.read_collection("orders")[0]["status"], "shipped")


if __name__ == "__main__":
    unittest.main()
