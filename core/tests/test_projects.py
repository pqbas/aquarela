from pathlib import Path

import pytest

COUNTS = {"todo": 0, "in_progress": 0, "in_review": 0, "done": 0}


def create(client, name):
    return client.post("/api/projects", json={"name": name, "type": "detection"})


def test_create_returns_the_project_and_its_folder(client, projects_dir):
    r = create(client, " Cats ")
    assert r.status_code == 201
    created = r.json()
    assert set(created) == {"id", "name", "type", "path", "created_at", "updated_at"}
    assert created["name"] == "Cats" and len(created["id"]) == 26
    assert Path(created["path"]) == (projects_dir / "Cats").resolve()
    assert Path(created["path"]).is_dir()
    assert list(Path(created["path"]).iterdir()) == []


def test_list_and_detail_show_the_project(client):
    created = create(client, "Cats").json()
    listed = client.get("/api/projects").json()
    assert len(listed) == 1
    assert {k: v for k, v in listed[0].items() if k in created} == created
    assert listed[0]["image_counts"] == COUNTS
    detail = client.get(f"/api/projects/{created['id']}").json()
    assert detail["path"] == created["path"] and detail["image_counts"] == COUNTS


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": "  ", "type": "detection"},
        {"name": 5, "type": "detection"},
        {"name": "Cats", "type": "detection", "path": "/tmp/elsewhere"},
        {"name": "Cats", "type": "detection", "root_path": "/tmp/elsewhere"},
        {"name": "Cats", "type": "detection", "owns_folder": False},
    ],
)
def test_invalid_body_is_rejected_and_creates_nothing(client, projects_dir, body):
    r = client.post("/api/projects", json=body)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"
    assert client.get("/api/projects").json() == []
    assert not projects_dir.exists() or list(projects_dir.iterdir()) == []


def test_unknown_project_is_404(client):
    r = client.get("/api/projects/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert client.patch("/api/projects/nope", json={"name": "x"}).status_code == 404


@pytest.mark.parametrize("name", ["cats", "CATS", " Cats "])
def test_name_taken_ignores_case_and_creates_no_folder(client, projects_dir, name):
    create(client, "Cats")
    r = create(client, name)
    assert r.status_code == 409 and r.json()["error"]["code"] == "name_taken"
    assert len(client.get("/api/projects").json()) == 1
    assert [p.name for p in projects_dir.iterdir()] == ["Cats"]


def test_rename_changes_the_name_only(client, projects_dir):
    created = create(client, "Cats").json()
    r = client.patch(f"/api/projects/{created['id']}", json={"name": "Dogs"})
    assert r.status_code == 200
    assert r.json()["name"] == "Dogs" and r.json()["path"] == created["path"]
    assert Path(created["path"]).is_dir()
    assert [p.name for p in projects_dir.iterdir()] == ["Cats"]


def test_rename_with_a_path_is_rejected_and_changes_nothing(client, tmp_path):
    created = create(client, "Cats").json()
    r = client.patch(
        f"/api/projects/{created['id']}",
        json={"name": "Dogs", "path": str(tmp_path)},
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
    assert client.get(f"/api/projects/{created['id']}").json()["name"] == "Cats"


def test_rename_to_a_taken_name_is_409_and_changes_nothing(client):
    create(client, "Cats")
    dogs = create(client, "Dogs").json()
    r = client.patch(f"/api/projects/{dogs['id']}", json={"name": "cATS"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "name_taken"
    assert client.get(f"/api/projects/{dogs['id']}").json()["name"] == "Dogs"


def test_rename_to_its_own_name_in_another_case_is_allowed(client):
    cats = create(client, "Cats").json()
    r = client.patch(f"/api/projects/{cats['id']}", json={"name": "CATS"})
    assert r.status_code == 200 and r.json()["name"] == "CATS"


def test_a_renamed_project_frees_its_old_name(client):
    cats = create(client, "Cats").json()
    client.patch(f"/api/projects/{cats['id']}", json={"name": "Dogs"})
    r = create(client, "Cats")
    assert r.status_code == 201
    assert r.json()["path"] != cats["path"]
