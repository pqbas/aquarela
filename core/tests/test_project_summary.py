"""Acceptance tests for edited_at, cover_image_id and first_unlabeled_image_id."""

import time

import pytest

FIELDS = {"edited_at", "cover_image_id", "first_unlabeled_image_id"}


def make_project(client, add_images, name, n):
    r = client.post("/api/projects", json={"name": name, "type": "detection"})
    assert r.status_code == 201
    pid = r.json()["id"]
    add_images(r.json(), [(100, 50)] * n)
    items = client.get(f"/api/projects/{pid}/images?limit=1000").json()["items"]
    return pid, [i["id"] for i in items]


def set_status(client, iid, status):
    r = client.patch(f"/api/images/{iid}", json={"status": status})
    assert r.status_code == 200


def detail(client, pid):
    r = client.get(f"/api/projects/{pid}")
    assert r.status_code == 200
    return r.json()


def from_list(client, pid):
    return next(p for p in client.get("/api/projects").json() if p["id"] == pid)


def tick():
    time.sleep(0.01)


@pytest.fixture
def one(client, add_images):
    pid, ids = make_project(client, add_images, "one", 3)
    return pid, ids


def test_new_fields_are_present_in_list_and_detail(client, one):
    pid, _ = one
    assert FIELDS <= set(detail(client, pid))
    assert FIELDS <= set(from_list(client, pid))


def test_cover_is_first_image_by_id(client, one):
    pid, ids = one
    assert detail(client, pid)["cover_image_id"] == ids[0]
    assert from_list(client, pid)["cover_image_id"] == ids[0]


def test_cover_stays_the_first_image_when_it_is_labeled(client, one):
    pid, ids = one
    set_status(client, ids[0], "done")
    assert detail(client, pid)["cover_image_id"] == ids[0]


def test_first_unlabeled_is_first_image_when_all_are_todo(client, one):
    pid, ids = one
    assert detail(client, pid)["first_unlabeled_image_id"] == ids[0]


def test_first_unlabeled_skips_done_and_in_review(client, one):
    pid, ids = one
    set_status(client, ids[0], "done")
    set_status(client, ids[1], "in_review")
    assert detail(client, pid)["first_unlabeled_image_id"] == ids[2]


def test_first_unlabeled_counts_in_progress_as_unlabeled(client, one):
    pid, ids = one
    set_status(client, ids[0], "done")
    set_status(client, ids[1], "in_progress")
    assert detail(client, pid)["first_unlabeled_image_id"] == ids[1]


def test_first_unlabeled_is_by_id_not_by_status_priority(client, one):
    pid, ids = one
    set_status(client, ids[0], "in_progress")
    assert detail(client, pid)["first_unlabeled_image_id"] == ids[0]


def test_first_unlabeled_moves_back_when_an_image_returns_to_todo(client, one):
    pid, ids = one
    for iid in ids:
        set_status(client, iid, "done")
    assert detail(client, pid)["first_unlabeled_image_id"] is None
    set_status(client, ids[1], "todo")
    assert detail(client, pid)["first_unlabeled_image_id"] == ids[1]


def test_first_unlabeled_is_null_when_everything_is_labeled(client, one):
    pid, ids = one
    set_status(client, ids[0], "done")
    set_status(client, ids[1], "in_review")
    set_status(client, ids[2], "done")
    assert detail(client, pid)["first_unlabeled_image_id"] is None
    assert from_list(client, pid)["first_unlabeled_image_id"] is None
    assert detail(client, pid)["cover_image_id"] == ids[0]


def test_project_without_images_has_null_cover_and_unlabeled(client, add_images):
    pid, _ = make_project(client, add_images, "empty", 0)
    for p in (detail(client, pid), from_list(client, pid)):
        assert p["cover_image_id"] is None
        assert p["first_unlabeled_image_id"] is None
        assert isinstance(p["edited_at"], int)


def test_edited_at_is_at_least_the_project_updated_at(client, one):
    pid, _ = one
    p = detail(client, pid)
    assert isinstance(p["edited_at"], int)
    assert p["edited_at"] >= p["updated_at"]


def test_changing_a_status_moves_edited_at_but_not_updated_at(client, one):
    pid, ids = one
    before = detail(client, pid)
    tick()
    set_status(client, ids[0], "done")
    after = detail(client, pid)
    assert after["edited_at"] > before["edited_at"]
    assert after["updated_at"] == before["updated_at"]


def test_renaming_moves_edited_at_and_updated_at(client, one):
    pid, _ = one
    before = detail(client, pid)
    tick()
    r = client.patch(f"/api/projects/{pid}", json={"name": "renamed"})
    assert r.status_code == 200
    after = detail(client, pid)
    assert after["edited_at"] > before["edited_at"]
    assert after["updated_at"] > before["updated_at"]


def test_saving_annotations_moves_edited_at_but_not_updated_at(client, one):
    pid, ids = one
    cid = client.post(
        f"/api/projects/{pid}/classes",
        json={"name": "cat", "color": "#ff0000", "key": "1"},
    ).json()["id"]
    before = detail(client, pid)
    tick()
    shape = {"id": "b1", "class_id": cid, "type": "box", "x": 1, "y": 1, "w": 5, "h": 5}
    r = client.put(
        f"/api/images/{ids[0]}/annotations", json={"version": 0, "shapes": [shape]}
    )
    assert r.status_code == 200
    after = detail(client, pid)
    assert after["edited_at"] > before["edited_at"]
    assert after["updated_at"] == before["updated_at"]


def test_editing_an_existing_label_moves_edited_at_again(client, one):
    pid, ids = one
    cid = client.post(
        f"/api/projects/{pid}/classes",
        json={"name": "cat", "color": "#ff0000", "key": "1"},
    ).json()["id"]
    url = f"/api/images/{ids[0]}/annotations"
    shape = {"id": "b1", "class_id": cid, "type": "box", "x": 1, "y": 1, "w": 5, "h": 5}
    r = client.put(url, json={"version": 0, "shapes": [shape]})
    version = r.json()["version"]
    first = detail(client, pid)["edited_at"]
    tick()
    moved = {**shape, "x": 10}
    r = client.put(url, json={"version": version, "shapes": [moved]})
    assert r.status_code == 200
    assert detail(client, pid)["edited_at"] > first


def test_editing_one_project_does_not_move_another(client, add_images):
    _, a_ids = make_project(client, add_images, "a", 2)
    b, _ = make_project(client, add_images, "b", 2)
    before = detail(client, b)["edited_at"]
    tick()
    set_status(client, a_ids[0], "done")
    assert detail(client, b)["edited_at"] == before


def test_list_has_per_project_values_and_equals_detail(client, add_images):
    a, a_ids = make_project(client, add_images, "a", 3)
    b, b_ids = make_project(client, add_images, "b", 2)
    c, _ = make_project(client, add_images, "c", 0)
    set_status(client, a_ids[0], "done")
    set_status(client, b_ids[0], "in_progress")
    items = {p["id"]: p for p in client.get("/api/projects").json()}
    assert len(items) == 3
    assert items[a]["cover_image_id"] == a_ids[0]
    assert items[a]["first_unlabeled_image_id"] == a_ids[1]
    assert items[b]["cover_image_id"] == b_ids[0]
    assert items[b]["first_unlabeled_image_id"] == b_ids[0]
    assert items[c]["cover_image_id"] is None
    for pid, p in items.items():
        assert p == detail(client, pid)


def test_unknown_project_detail_is_still_404(client):
    r = client.get("/api/projects/01JZZZZZZZZZZZZZZZZZZZZZZZ")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_project_listing_does_not_query_per_project(client, add_images):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    for i in range(6):
        make_project(client, add_images, f"p{i}", 2)
    count = {"n": 0}

    def on_exec(*_a, **_k):
        count["n"] += 1

    event.listen(Engine, "before_cursor_execute", on_exec)
    try:
        client.get("/api/projects")
        small = count["n"]
        for i in range(6, 12):
            make_project(client, add_images, f"p{i}", 2)
        count["n"] = 0
        client.get("/api/projects")
        large = count["n"]
    finally:
        event.remove(Engine, "before_cursor_execute", on_exec)
    assert large == small
