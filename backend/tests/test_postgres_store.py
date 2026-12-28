import unittest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import json
import tempfile
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.models import Base, Order, OrderItem, Product, User, Wishlist
from app.postgres_store import SQLAlchemyDataStore
from migrate_json_to_postgres import backup_json_data


class PostgresStoreTests(unittest.TestCase):
    def test_store_ping_checks_database_connection(self):
        engine = create_engine("sqlite://")
        store = SQLAlchemyDataStore(sessionmaker(bind=engine))
        store.ping()
        engine.dispose()

    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.store = SQLAlchemyDataStore(self.sessions)

    def tearDown(self):
        self.engine.dispose()

    def test_relational_schema_contains_required_domain_tables(self):
        expected = {
            "users", "products", "orders", "order_items", "carts", "cart_items",
            "wishlists", "product_reviews", "customer_events", "customer_segments",
            "recommendations", "campaigns", "campaign_logs", "marketing_consents", "payments",
        }
        self.assertTrue(expected.issubset(set(Base.metadata.tables)))

    def test_json_backup_copies_data_without_modifying_the_source(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "data"
            backups = Path(directory) / "backups"
            source.mkdir()
            original = [{"id": "synthetic-1", "value": "preserved"}]
            file = source / "products.json"
            file.write_text(json.dumps(original), encoding="utf-8")

            backup = backup_json_data(source, backups)

            self.assertEqual(json.loads(file.read_text(encoding="utf-8")), original)
            self.assertEqual(json.loads((backup / "products.json").read_text(encoding="utf-8")), original)

    def test_collection_store_round_trips_ordered_rows_and_mirrors_domain_tables(self):
        customers = [
            {"id": "customer-a", "email": "a@example.test", "name": "A", "interests": ["Shoes"]},
            {"id": "customer-b", "email": "b@example.test", "name": "B", "interests": ["Bags"]},
        ]
        products = [
            {"id": "p1", "name": "Sneaker", "category": "Shoes", "price": 10, "stock": 4},
            {"id": "p2", "name": "Bag", "category": "Bags", "price": 20, "stock": 3},
        ]
        carts = [
            {"customer_id": "customer-a", "product_id": "p1", "quantity": 1},
            {"customer_id": "customer-a", "product_id": "p2", "quantity": 2},
        ]

        self.store.write_collection("customers", customers)
        self.store.write_collection("products", products)
        self.store.write_collection("carts", carts)

        self.assertEqual(self.store.read_collection("customers"), customers)
        self.assertEqual(self.store.read_collection("products"), products)
        self.assertEqual(self.store.read_collection("carts"), carts)
        with self.sessions() as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(User)), 2)
            self.assertEqual(session.scalar(select(func.count()).select_from(Product)), 2)

    def test_orders_and_wishlists_are_mirrored_and_wishlist_removal_is_persisted(self):
        self.store.write_collection("customers", [{"id": "customer-a", "email": "a@example.test", "name": "A"}])
        self.store.write_collection("products", [{"id": "p1", "name": "Sneaker", "category": "Shoes", "price": 10}])
        self.store.write_collection("orders", [{
            "id": "order-a", "customer_id": "customer-a", "status": "demo_complete", "total": 10,
            "items": [{"product_id": "p1", "product_name": "Sneaker", "unit_price": 10, "quantity": 1}],
        }])
        wishlist = [{"customer_id": "customer-a", "product_id": "p1"}]
        self.store.write_collection("wishlists", wishlist)
        self.store.write_collection("wishlists", [])

        with self.sessions() as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(Order)), 1)
            self.assertEqual(session.scalar(select(func.count()).select_from(OrderItem)), 1)
            self.assertEqual(session.scalar(select(func.count()).select_from(Wishlist)), 0)


if __name__ == "__main__":
    unittest.main()
