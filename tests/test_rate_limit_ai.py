"""Tests for rate limiting, health/metrics, semantic search, tagger, and migrations."""
from __future__ import annotations

from fastapi.testclient import TestClient

from notevault.database import Base
from notevault.tasks import cleanup_expired_records


def test_login_rate_limit_returns_429_with_retry_after(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json={"username": "alice", "password": "Secret123"})
    for _ in range(5):
        r = client.post("/api/v1/auth/login", data={"username": "alice", "password": "Wrong1234"})
        assert r.status_code == 401

    sixth = client.post("/api/v1/auth/login", data={"username": "alice", "password": "Wrong1234"})
    assert sixth.status_code == 429
    assert "Retry-After" in sixth.headers


def test_semantic_search_related_and_suggest_tags(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    r1 = client.post(
        "/api/v1/notes",
        json={"title": "Viva prep checklist", "content": "Review chapters and slides", "tags": ["academic"]},
        headers=auth_headers,
    )
    assert r1.status_code == 201
    n1_id = r1.json()["id"]

    r2 = client.post(
        "/api/v1/notes",
        json={"title": "Supermarket milk bread", "content": "Weekly food list", "tags": ["groceries"]},
        headers=auth_headers,
    )
    assert r2.status_code == 201

    r3 = client.post(
        "/api/v1/notes",
        json={"title": "Thesis defense slides", "content": "Prepare dissertation overview", "tags": []},
        headers=auth_headers,
    )
    assert r3.status_code == 201
    n3_id = r3.json()["id"]

    # Query has no exact word overlap with "Viva prep checklist"
    sem = client.get(
        "/api/v1/notes/search/semantic?q=ideas+for+the+thesis+defense", headers=auth_headers
    )
    assert sem.status_code == 200
    titles = [item["note"]["title"] for item in sem.json()]
    assert titles[0] in ("Thesis defense slides", "Viva prep checklist")

    # Tag suggestion should suggest "academic" from nearest neighbor
    sug = client.get(f"/api/v1/notes/{n3_id}/suggest-tags", headers=auth_headers)
    assert sug.status_code == 200
    suggested_names = [s["name"] for s in sug.json()]
    assert "academic" in suggested_names

    rel = client.get(f"/api/v1/notes/{n1_id}/related", headers=auth_headers)
    assert rel.status_code == 200


def test_health_ready_metrics_and_cleanup(
    client: TestClient, db_session: object
) -> None:
    assert client.get("/").status_code == 200
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 200
    assert "notevault_requests_total" in client.get("/metrics").text
    assert Base.metadata.tables

    from sqlalchemy.orm import Session

    assert isinstance(db_session, Session)
    res = cleanup_expired_records(db_session)
    assert res["tokens_removed"] >= 0
