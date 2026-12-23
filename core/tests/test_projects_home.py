import threading

import pytest

from telescope import cli

STATUSES = {"todo", "in_progress", "in_review", "done"}


def create(client, add_images, name, images):
    r = client.post("/api/projects", json={"name": name, "type": "detection"})
    assert r.status_code == 201
    add_images(r.json(), [(8, 6)] * images)
    return r.json()


def listed(client):
    r = client.get("/api/projects")
    assert r.status_code == 200
    return r.json()


def test_list_is_empty_without_projects(client):
    assert listed(client) == []


def test_list_carries_counts_with_every_status(client, add_images):
    create(client, add_images, "Cats", 3)
    create(client, add_images, "Dogs", 2)
    create(client, add_images, "Empty", 0)
    items = listed(client)
    assert [p["name"] for p in items] == ["Cats", "Dogs", "Empty"]
    assert [p["image_counts"] for p in items] == [
        {"todo": 3, "in_progress": 0, "in_review": 0, "done": 0},
        {"todo": 2, "in_progress": 0, "in_review": 0, "done": 0},
        {"todo": 0, "in_progress": 0, "in_review": 0, "done": 0},
    ]
    assert all(set(p["image_counts"]) == STATUSES for p in items)


def test_list_counts_follow_status_changes(client, add_images):
    cats = create(client, add_images, "Cats", 4)
    dogs = create(client, add_images, "Dogs", 2)
    images = client.get(f"/api/projects/{cats['id']}/images").json()["items"]
    for image, status in zip(images, ["done", "done", "in_review"]):
        r = client.patch(f"/api/images/{image['id']}", json={"status": status})
        assert r.status_code == 200
    by_id = {p["id"]: p["image_counts"] for p in listed(client)}
    assert by_id[cats["id"]] == {
        "todo": 1,
        "in_progress": 0,
        "in_review": 1,
        "done": 2,
    }
    assert by_id[dogs["id"]]["todo"] == 2


def test_list_counts_match_the_detail(client, add_images):
    cats = create(client, add_images, "Cats", 3)
    first = client.get(f"/api/projects/{cats['id']}/images").json()["items"][0]
    client.patch(f"/api/images/{first['id']}", json={"status": "in_progress"})
    detail = client.get(f"/api/projects/{cats['id']}").json()
    assert listed(client)[0] == detail


def test_list_keeps_project_fields(client, add_images):
    created = create(client, add_images, "Cats", 1)
    item = listed(client)[0]
    assert item["id"] == created["id"]
    assert item["name"] == "Cats"
    assert item["path"] == created["path"]
    assert {"created_at", "updated_at"} <= set(item)


def test_list_drops_deleted_project(client, add_images):
    cats = create(client, add_images, "Cats", 1)
    create(client, add_images, "Dogs", 1)
    assert client.delete(f"/api/projects/{cats['id']}").status_code == 204
    assert [p["name"] for p in listed(client)] == ["Dogs"]


@pytest.fixture
def opened(client, monkeypatch):
    urls = []

    class Immediate:
        def __init__(self, interval, function, args=(), kwargs=None):
            self.function = function
            self.args = args
            self.kwargs = kwargs or {}
            self.daemon = True

        def start(self):
            self.function(*self.args, **self.kwargs)

        def cancel(self):
            pass

    monkeypatch.setattr(cli.webbrowser, "open", lambda url, *a, **k: urls.append(url))
    monkeypatch.setattr(cli.uvicorn, "run", lambda *a, **k: None)
    monkeypatch.setattr(threading, "Timer", Immediate)
    return urls


def test_command_without_folder_opens_the_home(client, opened):
    cli.main(["--port", "8123"])
    assert [u.rstrip("/") for u in opened] == ["http://127.0.0.1:8123"]
    assert listed(client) == []


def test_command_with_no_browser_opens_nothing(client, opened):
    cli.main(["--no-browser", "--port", "8123"])
    assert opened == []
