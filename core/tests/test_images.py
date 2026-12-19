"""Acceptance tests for the Images API, derived from docs/api.md."""

from pathlib import Path

import pytest

STATUSES = ["todo", "in_progress", "in_review", "done"]


def create_project(client, add_images, n=5):
    r = client.post("/api/projects", json={"name": "P", "type": "detection"})
    assert r.status_code == 201
    project = r.json()
    add_images(project, [(10 + i, 7 + i) for i in range(n)])
    return project


def list_all(client, pid, limit, status=None):
    """Walk every page and return (items, number of pages)."""
    items, pages, cursor = [], 0, None
    while True:
        url = f"/api/projects/{pid}/images?limit={limit}"
        if status:
            url += f"&status={status}"
        if cursor:
            url += f"&cursor={cursor}"
        r = client.get(url)
        assert r.status_code == 200
        body = r.json()
        items += body["items"]
        pages += 1
        cursor = body["next"]
        if cursor is None:
            return items, pages
        assert pages < 100, "pagination does not end"


@pytest.fixture
def pid(client, add_images):
    return create_project(client, add_images)["id"]


def test_lists_folder_images_with_size_and_todo_status(client, pid):
    items, _ = list_all(client, pid, 100)
    by_name = {i["name"]: i for i in items}
    assert set(by_name) == {f"img{i}.png" for i in range(5)}
    for i in range(5):
        it = by_name[f"img{i}.png"]
        assert (it["width"], it["height"]) == (10 + i, 7 + i)
        assert it["status"] == "todo"
        assert set(it) == {"id", "name", "width", "height", "status"}


def test_project_without_images_returns_empty_list(client, project):
    pid = project["id"]
    r = client.get(f"/api/projects/{pid}/images")
    assert r.status_code == 200 and r.json() == {"items": [], "next": None}


def test_pages_cover_everything_without_repeats(client, pid):
    items, pages = list_all(client, pid, 2)
    assert pages == 3
    assert len(items) == 5 and len({i["id"] for i in items}) == 5


def test_limit_is_respected_and_next_is_null_on_last_page(client, pid):
    first = client.get(f"/api/projects/{pid}/images?limit=2").json()
    assert len(first["items"]) == 2 and first["next"] is not None
    whole = client.get(f"/api/projects/{pid}/images").json()
    assert len(whole["items"]) == 5 and whole["next"] is None


@pytest.mark.parametrize("limit", [0, 1001])
def test_limit_out_of_range_is_rejected(client, pid, limit):
    r = client.get(f"/api/projects/{pid}/images?limit={limit}")
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"


def test_images_are_listed_by_id(client, pid):
    ids = [i["id"] for i in list_all(client, pid, 2)[0]]
    assert ids == sorted(ids)


def test_unknown_project_is_404(client):
    r = client.get("/api/projects/nope/images")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def folder_of(client, pid):
    return Path(client.get(f"/api/projects/{pid}").json()["path"])


def test_each_file_downloads_unchanged(client, pid):
    for it in list_all(client, pid, 2)[0]:
        r = client.get(f"/api/images/{it['id']}/file")
        assert r.status_code == 200
        assert r.content == (folder_of(client, pid) / it["name"]).read_bytes()


def test_file_of_unknown_image_is_404(client):
    r = client.get("/api/images/nope/file")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_file_removed_from_disk_is_404(client, pid):
    it = list_all(client, pid, 100)[0][0]
    (folder_of(client, pid) / it["name"]).unlink()
    r = client.get(f"/api/images/{it['id']}/file")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("status", STATUSES)
def test_status_changes_to_each_valid_value(client, pid, status):
    iid = list_all(client, pid, 100)[0][0]["id"]
    r = client.patch(f"/api/images/{iid}", json={"status": status})
    assert r.status_code == 200 and r.json()["status"] == status


def test_status_filter_pages_through_matching_images(client, pid):
    items, _ = list_all(client, pid, 100)
    moved = [i["id"] for i in items[:3]]
    for iid in moved:
        client.patch(f"/api/images/{iid}", json={"status": "done"})
    done, pages = list_all(client, pid, 2, status="done")
    assert [i["id"] for i in done] == moved and pages == 2
    assert len(list_all(client, pid, 100, status="todo")[0]) == 2
    assert list_all(client, pid, 100, status="in_progress")[0] == []


def test_project_counts_follow_status_changes(client, pid):
    items, _ = list_all(client, pid, 100)
    client.patch(f"/api/images/{items[0]['id']}", json={"status": "done"})
    client.patch(f"/api/images/{items[1]['id']}", json={"status": "in_progress"})
    counts = client.get(f"/api/projects/{pid}").json()["image_counts"]
    assert counts == {"todo": 3, "in_progress": 1, "in_review": 0, "done": 1}


def test_invalid_status_is_rejected_and_nothing_changes(client, pid):
    iid = list_all(client, pid, 100)[0][0]["id"]
    r = client.patch(f"/api/images/{iid}", json={"status": "bogus"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
    items, _ = list_all(client, pid, 100)
    assert next(i for i in items if i["id"] == iid)["status"] == "todo"


def test_status_of_unknown_image_is_404(client):
    r = client.patch("/api/images/nope", json={"status": "done"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
