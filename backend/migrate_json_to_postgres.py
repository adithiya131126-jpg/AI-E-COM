"""Back up and import existing JSON collections into the PostgreSQL store."""

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import make_engine
from app.postgres_store import SQLAlchemyDataStore


IMPORT_ORDER = ("customers", "users", "products", "events", "carts", "campaign_logs")


def backup_json_data(data_dir: Path, backup_root: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = backup_root / stamp
    destination.mkdir(parents=True, exist_ok=False)
    files = sorted(data_dir.glob("*.json"))
    for path in files:
        shutil.copy2(path, destination / path.name)
    if not files:
        raise RuntimeError(f"No JSON collection files found under {data_dir}.")
    return destination


def migrate(data_dir: Path, backup_root: Path) -> tuple[Path, dict[str, int]]:
    backup_path = backup_json_data(data_dir, backup_root)
    engine = make_engine()
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    store = SQLAlchemyDataStore(sessions)
    try:
        if not store.schema_ready():
            raise RuntimeError("Alembic schema is not ready. Run `alembic upgrade head` first.")

        names = list(IMPORT_ORDER)
        names.extend(path.stem for path in sorted(data_dir.glob("*.json")) if path.stem not in names)
        imported_rows: dict[str, list[dict]] = {}
        for name in names:
            path = data_dir / f"{name}.json"
            if not path.exists():
                continue
            with path.open("r", encoding="utf-8") as file:
                rows = json.load(file)
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise ValueError(f"Collection {name} must be a JSON array of objects.")
            imported_rows[name] = rows

        populated = [name for name in imported_rows if store.read_collection(name)]
        if populated:
            raise RuntimeError(
                "Import stopped because the target has existing collection data: "
                + ", ".join(populated)
                + ". Use a fresh staging database to preserve existing records."
            )

        counts = {}
        for name, rows in imported_rows.items():
            store.write_collection(name, rows)
            actual_count = len(store.read_collection(name))
            if actual_count != len(rows):
                raise RuntimeError(
                    f"Collection {name} count mismatch after import: expected {len(rows)}, got {actual_count}."
                )
            counts[name] = actual_count
        return backup_path, counts
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=settings.data_dir)
    parser.add_argument("--backup-dir", type=Path, default=settings.data_dir / "backups")
    args = parser.parse_args()
    backup_path, counts = migrate(args.data_dir, args.backup_dir)
    print(f"JSON backup preserved at: {backup_path}")
    for collection, count in counts.items():
        print(f"Imported {count} rows from {collection}.")
    print("Original JSON files were left unchanged.")


if __name__ == "__main__":
    main()
