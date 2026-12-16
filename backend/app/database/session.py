"""Async SQLAlchemy engine & session setup supporting SQLite (dev) and PostgreSQL (prod)."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config.settings import get_settings


class Base(DeclarativeBase):
    """Base ORM class for all 16 tables."""


def _ensure_sqlite_dir(database_url: str) -> None:
    if database_url.startswith("sqlite") and ":///" in database_url and ":memory:" not in database_url:
        raw_path = database_url.split(":///", 1)[1]
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


_settings = get_settings()


def _create_configured_engine(database_url: str):
    _ensure_sqlite_dir(database_url)
    eng = create_async_engine(database_url, echo=False, future=True)
    if database_url.startswith("sqlite"):
        @event.listens_for(eng.sync_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.close()
    return eng


engine = _create_configured_engine(_settings.database_url)
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


def configure_engine(database_url: str) -> None:
    """Reconfigure engine and session factory (used for test isolation or DB switching)."""
    global engine, AsyncSessionLocal
    engine = _create_configured_engine(database_url)
    AsyncSessionLocal = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def _ensure_visual_observation_columns(conn) -> None:
    """Safely add new visual_observations columns on existing SQLite databases."""
    if conn.dialect.name != "sqlite":
        return

    res = await conn.exec_driver_sql("PRAGMA table_info(visual_observations)")
    existing = {row[1] for row in res.fetchall()}
    migrations = {
        "face_partially_outside": "BOOLEAN DEFAULT 0",
        "upper_body_distance_status": "VARCHAR(24) DEFAULT 'unavailable'",
        "capture_interval_ms": "INTEGER DEFAULT 3000",
        "face_features_json": "JSON DEFAULT '{}'",
        "body_features_json": "JSON DEFAULT '{}'",
        "prediction_metadata_json": "JSON DEFAULT '{}'",
    }
    for col, ddl in migrations.items():
        if col not in existing:
            await conn.exec_driver_sql(f"ALTER TABLE visual_observations ADD COLUMN {col} {ddl}")


async def init_db() -> None:
    """Create tables in non-production environments (production uses `alembic upgrade head`)."""
    if get_settings().environment.lower() == "production":
        return

    import app.models.entities  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _ensure_visual_observation_columns(conn)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
