"""Pytest fixtures with isolated SQLite DB and per-test clean state."""
from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from notevault.config import Settings, get_settings
from notevault.database import Base, get_db
from notevault.dependencies import get_rate_limiter
from notevault.main import create_app
from notevault.security.rate_limit import RateLimiter


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        redis_url="",
        secret_key="test-secret-key-at-least-32-bytes-long-12345",
        access_token_minutes=15,
        refresh_token_days=7,
        login_rate_limit=5,
        register_rate_limit=50,
        refresh_rate_limit=50,
        global_rate_limit=500,
        rate_window_seconds=60,
        enable_ai=True,
    )


@pytest.fixture()
def db_session(test_settings: Settings) -> Generator[Session, None, None]:
    engine = create_engine(
        test_settings.database_url,
        future=True,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = session_local()
    try:
        yield db
        db.commit()
    finally:
        db.close()
        engine.dispose()


@pytest.fixture()
def client(
    db_session: Session, test_settings: Settings
) -> Generator[TestClient, None, None]:
    limiter = RateLimiter("")

    def _override_db() -> Generator[Session, None, None]:
        try:
            yield db_session
            db_session.commit()
        except Exception:
            db_session.rollback()
            raise

    app = create_app(test_settings)
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_rate_limiter] = lambda: limiter

    with TestClient(app) as c:
        yield c


def register_and_login(
    client: TestClient, username: str = "alice", password: str = "Secret123"
) -> dict[str, str]:
    reg = client.post("/api/v1/auth/register", json={"username": username, "password": password})
    assert reg.status_code in (201, 409)
    login = client.post("/api/v1/auth/login", data={"username": username, "password": password})
    assert login.status_code == 200
    tokens = login.json()
    return {
        "access_token": tokens["access_token"],
        "refresh_token": tokens["refresh_token"],
    }


@pytest.fixture()
def auth_headers(client: TestClient) -> dict[str, str]:
    tokens = register_and_login(client, "alice", "Secret123")
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture()
def second_user_headers(client: TestClient) -> dict[str, str]:
    tokens = register_and_login(client, "bob", "Secret456")
    return {"Authorization": f"Bearer {tokens['access_token']}"}
