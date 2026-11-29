"""SQLAlchemy 2.0 database engine and session management."""
from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from notevault.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def create_session_factory(database_url: str) -> sessionmaker[Session]:
    """Create a SQLAlchemy engine and session factory for *database_url*."""
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, future=True, connect_args=connect_args)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@lru_cache(maxsize=1)
def _get_session_local() -> sessionmaker[Session]:
    """Lazily create the engine+session factory the first time it is needed.

    Deferring this to call-time (instead of import-time) means importing any
    model module never triggers a DB connection attempt, which fixes Railway /
    Docker startup crashes when DATABASE_URL is not yet available at import time.
    """
    settings = get_settings()
    return create_session_factory(settings.database_url)


def get_db() -> Generator[Session, None, None]:
    """Yield a DB session with commit/rollback handling."""
    db = _get_session_local()()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

