"""Tests for Notes CRUD, ownership isolation, M2M tags, filtering, soft delete, and export."""
from __future__ import annotations

from fastapi.testclient import TestClient


def test_notes_crud_and_ownership_isolation(
    client: TestClient, auth_headers: dict[str, str], second_user_headers: dict[str, str]
) -> None:
    create = client.post(
        "/api/v1/notes",
        json={"title": "Thesis Plan", "content": "Outline chapters", "tags": ["Work", "Urgent"], "pinned": True},
        headers=auth_headers,
    )
    assert create.status_code == 201
    note = create.json()
    nid = note["id"]
    assert set(note["tags"]) == {"Work", "Urgent"}

    # User B cannot read, update, or delete User A's note
    assert client.get(f"/api/v1/notes/{nid}", headers=second_user_headers).status_code == 404
    assert (
        client.patch(f"/api/v1/notes/{nid}", json={"title": "Hacked"}, headers=second_user_headers).status_code
        == 404
    )
    assert client.delete(f"/api/v1/notes/{nid}", headers=second_user_headers).status_code == 404

    # Update via PUT and PATCH
    upd = client.patch(
        f"/api/v1/notes/{nid}",
        json={"title": "Thesis Plan v2", "archived": True},
        headers=auth_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["title"] == "Thesis Plan v2"
    assert upd.json()["archived"] is True

    # Soft delete and restore
    assert client.delete(f"/api/v1/notes/{nid}", headers=auth_headers).status_code == 204
    assert client.get(f"/api/v1/notes/{nid}", headers=auth_headers).status_code == 404
    restored = client.post(f"/api/v1/notes/{nid}/restore", headers=auth_headers)
    assert restored.status_code == 200
    assert client.get(f"/api/v1/notes/{nid}", headers=auth_headers).status_code == 200


def test_tag_filtering_and_case_insensitive_uniqueness(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    client.post(
        "/api/v1/notes",
        json={"title": "N1", "content": "alpha", "tags": ["work", "urgent"]},
        headers=auth_headers,
    )
    client.post(
        "/api/v1/notes",
        json={"title": "N2", "content": "beta", "tags": ["work"]},
        headers=auth_headers,
    )

    all_match = client.get(
        "/api/v1/notes?tag=work&tag=urgent&match=all", headers=auth_headers
    ).json()
    assert all_match["total"] == 1
    assert all_match["items"][0]["title"] == "N1"

    any_match = client.get(
        "/api/v1/notes?tag=work&tag=urgent&match=any", headers=auth_headers
    ).json()
    assert any_match["total"] == 2

    # Case-insensitive duplicate tag rejected
    dup_tag = client.post("/api/v1/tags", json={"name": "WORK"}, headers=auth_headers)
    assert dup_tag.status_code == 409

    tags_list = client.get("/api/v1/tags", headers=auth_headers).json()
    counts = {t["name"].lower(): t["note_count"] for t in tags_list}
    assert counts["work"] == 2
    assert counts["urgent"] == 1

    # Export JSON and Markdown
    assert client.get("/api/v1/notes/export?fmt=json", headers=auth_headers).status_code == 200
    assert client.get("/api/v1/notes/export?fmt=markdown", headers=auth_headers).status_code == 200
