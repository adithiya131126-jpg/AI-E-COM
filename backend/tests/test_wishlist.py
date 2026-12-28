import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app.auth import AuthService
from app.data_store import JsonDataStore
from app.security import SlidingWindowRateLimiter


class WishlistApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = JsonDataStore(Path(self.temp_dir.name))
        self.store.write_collection(
            "products",
            [
                {"id": "p1", "name": "Everyday Sneaker", "category": "Sneakers", "subcategory": "Casual", "price": 1000, "stock": 5},
                {"id": "p2", "name": "Canvas Bag", "category": "Bags", "subcategory": "Tote", "price": 500, "stock": 5},
            ],
        )
        for name in ("users", "carts", "orders", "events", "wishlists", "campaign_logs"):
            self.store.write_collection(name, [])

        self.original_store = main.data_store
        self.original_auth_service = main.auth_service
        self.original_rate_limiter = main.rate_limiter
        self.original_demo_mode = main.settings.demo_mode
        self.original_local_admin_mode = main.settings.local_admin_mode

        main.data_store = self.store
        main.auth_service = AuthService(self.store, "test-secret-that-is-at-least-32-characters", 60)
        main.rate_limiter = SlidingWindowRateLimiter()
        main.settings.demo_mode = False
        main.settings.local_admin_mode = False
        self.client = TestClient(main.app)

    def tearDown(self):
        main.data_store = self.original_store
        main.auth_service = self.original_auth_service
        main.rate_limiter = self.original_rate_limiter
        main.settings.demo_mode = self.original_demo_mode
        main.settings.local_admin_mode = self.original_local_admin_mode
        self.temp_dir.cleanup()

    def _register(self, email, name):
        response = self.client.post(
            "/api/auth/register",
            json={
                "email": email,
                "password": "StrongTestPassword123!",
                "name": name,
                "marketing_consent": True,
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        login = self.client.post("/api/auth/login", json={"email": email, "password": "StrongTestPassword123!"})
        self.assertEqual(login.status_code, 200, login.text)
        body = login.json()
        return body["user"]["id"], body["access_token"]

    @staticmethod
    def _auth(token):
        return {"Authorization": f"Bearer {token}"}

    def test_authenticated_customer_can_add_remove_and_read_own_wishlist(self):
        customer_id, token = self._register("wishlist-a@example.test", "Wishlist A")

        add_one = self.client.post(
            "/api/wishlist/toggle",
            json={"customer_id": customer_id, "product_id": "p1"},
            headers=self._auth(token),
        )
        self.assertEqual(add_one.status_code, 200, add_one.text)
        self.assertTrue(add_one.json()["saved"])
        self.assertEqual(add_one.json()["product_ids"], ["p1"])

        add_two = self.client.post(
            "/api/wishlist/toggle",
            json={"customer_id": customer_id, "product_id": "p2"},
            headers=self._auth(token),
        )
        self.assertEqual(add_two.status_code, 200, add_two.text)
        self.assertEqual(add_two.json()["product_ids"], ["p1", "p2"])

        remove_one = self.client.post(
            "/api/wishlist/toggle",
            json={"customer_id": customer_id, "product_id": "p1"},
            headers=self._auth(token),
        )
        self.assertEqual(remove_one.status_code, 200, remove_one.text)
        self.assertFalse(remove_one.json()["saved"])
        self.assertEqual(remove_one.json()["product_ids"], ["p2"])

        listed = self.client.get(f"/api/wishlist/{customer_id}", headers=self._auth(token))
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json(), ["p2"])

    def test_customer_cannot_read_or_write_another_customers_wishlist(self):
        customer_a, token_a = self._register("wishlist-isolation-a@example.test", "Isolation A")
        customer_b, token_b = self._register("wishlist-isolation-b@example.test", "Isolation B")

        own = self.client.post(
            "/api/wishlist/toggle",
            json={"customer_id": customer_b, "product_id": "p2"},
            headers=self._auth(token_b),
        )
        self.assertEqual(own.status_code, 200, own.text)

        cross_read = self.client.get(f"/api/wishlist/{customer_b}", headers=self._auth(token_a))
        self.assertEqual(cross_read.status_code, 403)

        cross_write = self.client.post(
            "/api/wishlist/toggle",
            json={"customer_id": customer_b, "product_id": "p1"},
            headers=self._auth(token_a),
        )
        self.assertEqual(cross_write.status_code, 403)

        still_own = self.client.get(f"/api/wishlist/{customer_b}", headers=self._auth(token_b))
        self.assertEqual(still_own.status_code, 200)
        self.assertEqual(still_own.json(), ["p2"])

    def test_wishlist_requires_authentication(self):
        customer_id, _ = self._register("wishlist-auth@example.test", "Auth Check")
        self.assertEqual(self.client.get(f"/api/wishlist/{customer_id}").status_code, 401)
        self.assertEqual(
            self.client.post("/api/wishlist/toggle", json={"customer_id": customer_id, "product_id": "p1"}).status_code,
            401,
        )

    def test_wishlist_demo_mode_allows_anonymous_access(self):
        original_demo_mode = main.settings.demo_mode
        main.settings.demo_mode = True
        try:
            added = main.toggle_wishlist(main.WishlistRequest(customer_id="customer-a", product_id="p1"), None)
            self.assertTrue(added["saved"])
            self.assertEqual(added["product_ids"], ["p1"])
            removed = main.toggle_wishlist(main.WishlistRequest(customer_id="customer-a", product_id="p1"), None)
            self.assertFalse(removed["saved"])
            self.assertEqual(removed["product_ids"], [])
        finally:
            main.settings.demo_mode = original_demo_mode