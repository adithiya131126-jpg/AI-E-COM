import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from migrate_json_to_postgres import migrate


class FakeEngine:
    def __init__(self):
        self.disposed = False

    def dispose(self):
        self.disposed = True


class FakeStore:
    def __init__(self, existing=None):
        self.rows = dict(existing or {})
        self.writes = []

    def schema_ready(self):
        return True

    def read_collection(self, name):
        return self.rows.get(name, [])

    def write_collection(self, name, rows):
        self.writes.append(name)
        self.rows[name] = rows


class JsonImportTests(unittest.TestCase):
    def make_source(self, data_dir):
        data_dir.mkdir()
        (data_dir / "products.json").write_text(
            json.dumps([{"id": "p1"}, {"id": "p2"}]), encoding="utf-8"
        )

    def test_import_requires_empty_target_and_verifies_collection_counts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data_dir = root / "data"
            self.make_source(data_dir)
            store = FakeStore()
            engine = FakeEngine()
            with patch("migrate_json_to_postgres.make_engine", return_value=engine), patch(
                "migrate_json_to_postgres.sessionmaker", return_value="sessions"
            ), patch("migrate_json_to_postgres.SQLAlchemyDataStore", return_value=store):
                backup, counts = migrate(data_dir, root / "backups")

            self.assertEqual(counts, {"products": 2})
            self.assertEqual(len(store.rows["products"]), 2)
            self.assertEqual(json.loads((backup / "products.json").read_text(encoding="utf-8")), store.rows["products"])
            self.assertTrue(engine.disposed)
            self.assertEqual(json.loads((data_dir / "products.json").read_text(encoding="utf-8")), store.rows["products"])

    def test_import_stops_before_write_if_target_collection_has_rows(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data_dir = root / "data"
            self.make_source(data_dir)
            store = FakeStore({"products": [{"id": "existing"}]})
            engine = FakeEngine()
            with patch("migrate_json_to_postgres.make_engine", return_value=engine), patch(
                "migrate_json_to_postgres.sessionmaker", return_value="sessions"
            ), patch("migrate_json_to_postgres.SQLAlchemyDataStore", return_value=store):
                with self.assertRaisesRegex(RuntimeError, "fresh staging database"):
                    migrate(data_dir, root / "backups")

            self.assertEqual(store.writes, [])
            self.assertTrue(engine.disposed)

    def test_import_requires_migrated_schema(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data_dir = root / "data"
            self.make_source(data_dir)
            store = FakeStore()
            store.schema_ready = lambda: False
            engine = FakeEngine()
            with patch("migrate_json_to_postgres.make_engine", return_value=engine), patch(
                "migrate_json_to_postgres.sessionmaker", return_value="sessions"
            ), patch("migrate_json_to_postgres.SQLAlchemyDataStore", return_value=store):
                with self.assertRaisesRegex(RuntimeError, "alembic upgrade head"):
                    migrate(data_dir, root / "backups")

            self.assertEqual(store.writes, [])
            self.assertTrue(engine.disposed)


if __name__ == "__main__":
    unittest.main()
