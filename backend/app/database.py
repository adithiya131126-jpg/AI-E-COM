"""SQLAlchemy engine/session factory used by PostgreSQL-backed deployments."""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings


def normalize_postgres_url(url: str) -> str:
    """Use the installed psycopg 3 driver for provider-standard PostgreSQL URLs."""
    normalized = url.strip()
    if normalized.startswith("postgres://"):
        return "postgresql+psycopg://" + normalized[len("postgres://"):]
    if normalized.startswith("postgresql://"):
        return "postgresql+psycopg://" + normalized[len("postgresql://"):]
    return normalized


def make_engine(database_url: str | None = None):
    url = normalize_postgres_url(database_url or settings.database_url)
    if not url:
        raise RuntimeError("DATABASE_URL is required when DATA_BACKEND=postgres.")
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout_seconds,
        pool_recycle=settings.database_pool_recycle_seconds,
    )


def make_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=make_engine(database_url), expire_on_commit=False)
