"""Small data access boundary. The app uses JSON locally; Firestore can fit here later."""

import json
from pathlib import Path
from typing import Any, Protocol

from app.config import settings


class DataStore(Protocol):
    def read_collection(self, name: str) -> list[dict[str, Any]]: ...
    def write_collection(self, name: str, rows: list[dict[str, Any]]) -> None: ...


class JsonDataStore:
    """Stores each collection as a JSON array in the configured local data folder."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def read_collection(self, name: str) -> list[dict[str, Any]]:
        path = self._path(name)
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def write_collection(self, name: str, rows: list[dict[str, Any]]) -> None:
        with self._path(name).open("w", encoding="utf-8") as file:
            json.dump(rows, file, indent=2)

    def _path(self, name: str) -> Path:
        # Collection names are internal identifiers, not user supplied file paths.
        if not name.replace("_", "").isalnum():
            raise ValueError("Invalid collection name")
        return self.data_dir / f"{name}.json"


def create_data_store() -> DataStore:
    """Select JSON for local development or PostgreSQL for relational deployments."""
    backend = settings.data_backend.lower()
    if backend == "json":
        return JsonDataStore(settings.data_dir)
    if backend == "postgres":
        from app.database import make_session_factory
        from app.postgres_store import SQLAlchemyDataStore

        return SQLAlchemyDataStore(make_session_factory())
    raise ValueError("DATA_BACKEND must be either 'json' or 'postgres'.")


data_store = create_data_store()
