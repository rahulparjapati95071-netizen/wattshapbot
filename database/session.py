"""Database engine, connection pooling, session context manager, and health checks."""

from __future__ import annotations

from contextlib import contextmanager
import logging
import os
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from config import normalize_database_url
from database.models import Base

logger = logging.getLogger("study_coach_bot.database")

_ENGINE: Engine | None = None
_SESSION_FACTORY: sessionmaker[Session] | None = None
_ACTIVE_URL: str = ""


def get_database_url() -> str:
    return normalize_database_url(os.environ.get("DATABASE_URL", ""))


def get_engine(database_url: str | None = None) -> Engine | None:
    """Create or return the singleton SQLAlchemy Engine with pooling when configured."""
    global _ENGINE, _SESSION_FACTORY, _ACTIVE_URL
    url = normalize_database_url(database_url) if database_url is not None else get_database_url()
    if not url:
        return None

    if _ENGINE is not None and _ACTIVE_URL == url:
        return _ENGINE

    kwargs: dict[str, object] = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_size"] = 5
        kwargs["max_overflow"] = 10
        kwargs["pool_recycle"] = 1800

    _ENGINE = create_engine(url, **kwargs)
    _SESSION_FACTORY = sessionmaker(bind=_ENGINE, autoflush=False, expire_on_commit=False)
    _ACTIVE_URL = url
    return _ENGINE


def reset_engine() -> None:
    """Dispose cached engine (used in tests when swapping DATABASE_URL)."""
    global _ENGINE, _SESSION_FACTORY, _ACTIVE_URL
    if _ENGINE is not None:
        _ENGINE.dispose()
    _ENGINE = None
    _SESSION_FACTORY = None
    _ACTIVE_URL = ""


def init_database(database_url: str | None = None) -> bool:
    """Initialize pgvector extension (on PostgreSQL) and create tables if missing."""
    engine = get_engine(database_url)
    if engine is None:
        return False
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)
    return True


@contextmanager
def get_db_session(database_url: str | None = None) -> Iterator[Session]:
    """Provide a transactional SQLAlchemy Session scope."""
    engine = get_engine(database_url)
    if engine is None or _SESSION_FACTORY is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    session = _SESSION_FACTORY()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_health() -> dict[str, object]:
    """Verify live database connectivity without exposing credentials."""
    engine = get_engine()
    if engine is None:
        return {"configured": False, "ok": False, "dialect": None}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"configured": True, "ok": True, "dialect": engine.dialect.name}
    except Exception as exc:
        logger.warning("Database health check failed: %s", exc)
        return {"configured": True, "ok": False, "dialect": engine.dialect.name, "error": type(exc).__name__}
