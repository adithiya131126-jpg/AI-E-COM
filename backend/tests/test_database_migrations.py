import tempfile
import unittest
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


class AlembicMigrationTests(unittest.TestCase):
    def test_initial_migration_creates_relational_tables(self):
        backend_dir = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "migration-test.sqlite"
            config = Config(str(backend_dir / "alembic.ini"))
            config.set_main_option("script_location", str(backend_dir / "alembic"))
            config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")

            command.upgrade(config, "head")

            engine = create_engine(f"sqlite:///{database_path.as_posix()}")
            tables = set(inspect(engine).get_table_names())
            engine.dispose()

        self.assertTrue({"users", "products", "orders", "order_items", "carts", "cart_items", "wishlists", "product_reviews", "customer_events", "customer_segments", "recommendations", "campaigns", "campaign_logs", "marketing_consents", "payments", "collection_documents", "alembic_version"}.issubset(tables))

    def test_initial_migration_refuses_destructive_automatic_downgrade(self):
        backend_dir = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "migration-test.sqlite"
            config = Config(str(backend_dir / "alembic.ini"))
            config.set_main_option("script_location", str(backend_dir / "alembic"))
            config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
            command.upgrade(config, "head")
            with self.assertRaisesRegex(RuntimeError, "cannot be downgraded automatically"):
                command.downgrade(config, "base")
            engine = create_engine(f"sqlite:///{database_path.as_posix()}")
            tables = set(inspect(engine).get_table_names())
            engine.dispose()
        self.assertIn("products", tables)


if __name__ == "__main__":
    unittest.main()
