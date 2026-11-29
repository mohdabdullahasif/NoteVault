"""Tests for auth hardening, token rotation, reuse detection, blacklist, and lockout."""
from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import register_and_login


def test_register_validation_and_duplicate(client: TestClient) -> None:
    bad_pw = client.post(
        "/api/v1/auth/register", json={"username": "alice", "password": "onlyletters"}
    )
    assert bad_pw.status_code == 422

    ok = client.post("/api/v1/auth/register", json={"username": "alice", "password": "Secret123"})
    assert ok.status_code == 201

    dup = client.post("/api/v1/auth/register", json={"username": "alice", "password": "Secret123"})
    assert dup.status_code == 409


def test_login_no_user_enumeration(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json={"username": "alice", "password": "Secret123"})
    r1 = client.post("/api/v1/auth/login", data={"username": "alice", "password": "Wrong1234"})
    r2 = client.post("/api/v1/auth/login", data={"username": "nobody", "password": "Wrong1234"})
    assert r1.status_code == 401
    assert r2.status_code == 401
    assert r1.json() == r2.json()


def test_refresh_rotation_and_reuse_detection(client: TestClient) -> None:
    tokens = register_and_login(client, "alice", "Secret123")
    rt1 = tokens["refresh_token"]

    # Normal rotation
    r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert r1.status_code == 200
    rt2 = r1.json()["refresh_token"]
    assert rt2 != rt1

    # Reuse of rt1 revokes the entire family (including rt2!)
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert reused.status_code == 401

    after_family_revoked = client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert after_family_revoked.status_code == 401


def test_logout_blacklists_access_token_immediately(client: TestClient) -> None:
    tokens = register_and_login(client, "alice", "Secret123")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

    out = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=headers,
    )
    assert out.status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_logout_all_and_change_password(client: TestClient) -> None:
    t1 = register_and_login(client, "alice", "Secret123")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}

    assert client.post("/api/v1/auth/logout-all", headers=h1).status_code == 204
    assert client.get("/api/v1/auth/me", headers=h1).status_code == 401

    t2 = register_and_login(client, "alice", "Secret123")
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}
    cp = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "Secret123", "new_password": "NewSecret999"},
        headers=h2,
    )
    assert cp.status_code == 204
    assert client.get("/api/v1/auth/me", headers=h2).status_code == 401

    # Old password fails, new password works
    assert (
        client.post("/api/v1/auth/login", data={"username": "alice", "password": "Secret123"}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login", data={"username": "alice", "password": "NewSecret999"}
        ).status_code
        == 200
    )
