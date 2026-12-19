import io

import pytest
from PIL import Image

PALETTE = [
    "#e86a92",
    "#4f9dde",
    "#f2a93b",
    "#3fb68b",
    "#9b6ad6",
    "#e5533d",
    "#2bb3c0",
    "#c4b43a",
    "#d35fb7",
    "#7a8a99",
]
MISSING = "01JZZZZZZZZZZZZZZZZZZZZZZZ"


def curl(project, cid=""):
    return f"/api/projects/{project['id']}/classes" + (f"/{cid}" if cid else "")


def create(client, project, **body):
    return client.post(curl(project), json=body)


def new(client, project, name, **body):
    r = create(client, project, name=name, **body)
    assert r.status_code == 201, r.text
    return r.json()


def listing(client, project):
    return client.get(curl(project)).json()


def code(r):
    return r.json()["error"]["code"]


def add_image(client, project, name="a.png"):
    buf = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(buf, "PNG")
    r = client.post(
        f"/api/projects/{project['id']}/images",
        files=[("files", (name, buf.getvalue(), "image/png"))],
    )
    assert r.status_code in (200, 201), r.text
    items = client.get(f"/api/projects/{project['id']}/images").json()["items"]
    return next(i["id"] for i in items if i["name"] == name)


def seed(client, iid, shapes):
    cur = client.get(f"/api/images/{iid}/annotations").json()["version"]
    r = client.put(
        f"/api/images/{iid}/annotations", json={"version": cur, "shapes": shapes}
    )
    assert r.status_code == 200, r.text


def point(sid, cid):
    return {"id": sid, "class_id": cid, "type": "point", "x": 1, "y": 2}


def box(sid, cid):
    return {"id": sid, "class_id": cid, "type": "box", "x": 1, "y": 1, "w": 5, "h": 5}


def poly(sid, cid):
    return {
        "id": sid,
        "class_id": cid,
        "type": "polygon",
        "points": [[1, 1], [9, 1], [5, 9]],
    }


def test_default_color_follows_palette_order(client, project):
    colors = [new(client, project, f"c{i}")["color"] for i in range(10)]
    assert colors == PALETTE


def test_default_color_is_first_free_and_freed_color_is_reused(client, project):
    a, b, _c = (new(client, project, n) for n in "abc")
    assert client.delete(curl(project, b["id"])).status_code == 204
    assert new(client, project, "d")["color"] == PALETTE[1]
    client.patch(curl(project, a["id"]), json={"color": "#000000"})
    assert new(client, project, "e")["color"] == PALETTE[0]


def test_default_color_repeats_by_class_count_when_all_ten_are_used(client, project):
    for i in range(10):
        new(client, project, f"c{i}")
    assert new(client, project, "c10")["color"] == PALETTE[0]
    assert new(client, project, "c11")["color"] == PALETTE[1]


def test_color_is_stored_lowercase(client, project):
    c = new(client, project, "a", color="#E86A92")
    assert c["color"] == "#e86a92"
    r = client.patch(curl(project, c["id"]), json={"color": "#ABCDEF"})
    assert r.json()["color"] == "#abcdef"
    assert listing(client, project)[0]["color"] == "#abcdef"


def test_default_key_is_lowest_free_digit(client, project):
    keys = [new(client, project, f"c{i}")["key"] for i in range(3)]
    assert keys == ["1", "2", "3"]
    client.delete(curl(project, listing(client, project)[1]["id"]))
    assert new(client, project, "again")["key"] == "2"


def test_default_key_is_null_when_all_nine_are_taken(client, project):
    for i in range(9):
        new(client, project, f"c{i}")
    assert new(client, project, "ten")["key"] is None


def test_explicit_null_key_creates_class_without_key(client, project):
    assert new(client, project, "a", key=None)["key"] is None
    assert new(client, project, "b")["key"] == "1"


def test_patch_key_missing_keeps_and_null_removes(client, project):
    a = new(client, project, "a")
    r = client.patch(curl(project, a["id"]), json={"name": "b"})
    assert r.json()["key"] == "1"
    r = client.patch(curl(project, a["id"]), json={"key": None})
    assert r.json()["key"] is None


def test_patch_key_taken_changes_nothing_and_never_swaps(client, project):
    a, b = new(client, project, "a"), new(client, project, "b")
    r = client.patch(curl(project, b["id"]), json={"key": a["key"], "name": "z"})
    assert r.status_code == 409 and code(r) == "key_taken"
    assert [(c["name"], c["key"]) for c in listing(client, project)] == [
        ("a", "1"),
        ("b", "2"),
    ]


def test_create_with_taken_key_is_key_taken(client, project):
    new(client, project, "a", key="5")
    r = create(client, project, name="b", key="5")
    assert r.status_code == 409 and code(r) == "key_taken"


@pytest.mark.parametrize("second", ["cat", "CAT", "  Cat  "])
def test_names_are_unique_ignoring_case_and_trimmed(client, project, second):
    new(client, project, "Cat")
    r = create(client, project, name=second)
    assert r.status_code == 409 and code(r) == "name_taken"


def test_name_is_trimmed_and_keeps_typed_case(client, project):
    assert new(client, project, "  Dog  ")["name"] == "Dog"


def test_patch_name_taken_ignores_case(client, project):
    new(client, project, "Cat")
    b = new(client, project, "b")
    r = client.patch(curl(project, b["id"]), json={"name": "cAt"})
    assert r.status_code == 409 and code(r) == "name_taken"


def test_rename_to_same_name_or_other_case_is_allowed(client, project):
    a = new(client, project, "cat")
    same = client.patch(curl(project, a["id"]), json={"name": "cat"})
    assert same.status_code == 200 and same.json() == a
    r = client.patch(curl(project, a["id"]), json={"name": "Cat"})
    assert r.status_code == 200 and r.json()["name"] == "Cat"


@pytest.mark.parametrize(
    "body",
    [
        {"name": ""},
        {"name": "   "},
        {"name": None},
        {"color": "#xyz"},
        {"color": "#fff"},
        {"color": "e86a92"},
        {"color": "#e86a9"},
        {"color": None},
        {"key": "0"},
        {"key": "10"},
        {"key": "a"},
        {"key": 1},
    ],
)
def test_patch_and_post_validation_is_422(client, project, body):
    a = new(client, project, "a")
    r = client.patch(curl(project, a["id"]), json=body)
    assert r.status_code == 422 and code(r) == "invalid_request"
    if body.get("name", "x") is not None and body.get("color", "#000000") is not None:
        r = create(client, project, **{"name": "n"} | body)
        assert r.status_code == 422 and code(r) == "invalid_request"
    assert listing(client, project) == [a]


@pytest.mark.parametrize("position", [-1, "1", 1.5, None])
def test_invalid_position_is_422(client, project, position):
    a = new(client, project, "a")
    r = client.patch(curl(project, a["id"]), json={"position": position})
    assert r.status_code == 422 and code(r) == "invalid_request"


def test_positions_stay_contiguous_after_delete(client, project):
    a, *_ = (new(client, project, n) for n in "abc")
    client.delete(curl(project, a["id"]))
    rows = listing(client, project)
    assert [(x["name"], x["position"]) for x in rows] == [("b", 0), ("c", 1)]
    assert new(client, project, "d")["position"] == 2


def test_reorder_shifts_others_past_end_goes_last_same_changes_nothing(client, project):
    _a, b, c = (new(client, project, n) for n in "abc")
    client.patch(curl(project, c["id"]), json={"position": 0})
    assert [x["name"] for x in listing(client, project)] == ["c", "a", "b"]
    client.patch(curl(project, c["id"]), json={"position": 99})
    rows = listing(client, project)
    assert [x["name"] for x in rows] == ["a", "b", "c"]
    assert [x["position"] for x in rows] == [0, 1, 2]
    r = client.patch(curl(project, b["id"]), json={"position": 1})
    assert r.status_code == 200 and listing(client, project) == rows


@pytest.fixture
def used(client, project):
    cls = new(client, project, "used")
    other = new(client, project, "other")
    img1 = add_image(client, project, "a.png")
    img2 = add_image(client, project, "b.png")
    img3 = add_image(client, project, "c.png")
    seed(client, img1, [point("p1", cls["id"]), box("b1", cls["id"])])
    seed(client, img2, [poly("g1", cls["id"]), point("p2", other["id"])])
    seed(client, img3, [point("p3", other["id"])])
    return {"cls": cls, "other": other, "images": (img1, img2, img3)}


def test_shapes_count_is_read_only_and_counts_every_type(client, project, used):
    rows = {c["name"]: c for c in listing(client, project)}
    assert rows["used"]["shapes"] == 3 and rows["other"]["shapes"] == 2
    assert new(client, project, "fresh")["shapes"] == 0
    r = client.patch(curl(project, used["cls"]["id"]), json={"shapes": 0})
    assert r.status_code in (200, 422)
    assert r.status_code == 422 or r.json()["shapes"] == 3


def test_delete_class_in_use_is_409_with_details_and_deletes_nothing(
    client, project, used
):
    r = client.delete(curl(project, used["cls"]["id"]))
    assert r.status_code == 409 and code(r) == "class_in_use"
    assert r.json()["error"]["details"] == {"shapes": 3, "images": 2}
    assert len(listing(client, project)) == 2


def test_delete_without_shapes_is_204_in_both_forms(client, project):
    a, b = new(client, project, "a"), new(client, project, "b")
    assert client.delete(curl(project, a["id"])).status_code == 204
    r = client.delete(curl(project, b["id"]) + "?with_labels=true")
    assert r.status_code == 204
    assert listing(client, project) == []


def test_delete_with_labels_removes_shapes_and_bumps_only_affected_versions(
    client, project, used
):
    img1, img2, img3 = used["images"]
    before = {
        i: client.get(f"/api/images/{i}/annotations").json() for i in used["images"]
    }
    r = client.delete(curl(project, used["cls"]["id"]) + "?with_labels=true")
    assert r.status_code == 204
    after = {
        i: client.get(f"/api/images/{i}/annotations").json() for i in used["images"]
    }
    assert after[img1] == {"version": before[img1]["version"] + 1, "shapes": []}
    assert after[img2]["version"] == before[img2]["version"] + 1
    assert [s["id"] for s in after[img2]["shapes"]] == ["p2"]
    assert after[img3] == before[img3]
    assert [c["name"] for c in listing(client, project)] == ["other"]
    assert listing(client, project)[0]["position"] == 0


def test_delete_with_labels_keeps_statuses(client, project, used):
    img1 = used["images"][0]
    client.patch(f"/api/images/{img1}", json={"status": "done"})
    client.delete(curl(project, used["cls"]["id"]) + "?with_labels=true")
    items = client.get(f"/api/projects/{project['id']}/images").json()["items"]
    assert {i["id"]: i["status"] for i in items}[img1] == "done"


def test_delete_with_labels_makes_old_editor_version_conflict(client, project, used):
    img1 = used["images"][0]
    old = client.get(f"/api/images/{img1}/annotations").json()["version"]
    client.delete(curl(project, used["cls"]["id"]) + "?with_labels=true")
    r = client.put(
        f"/api/images/{img1}/annotations", json={"version": old, "shapes": []}
    )
    assert r.status_code == 409 and code(r) == "version_conflict"


@pytest.mark.parametrize("value", ["yes", "1", "TRUE", "", "0"])
def test_with_labels_invalid_value_is_422_and_deletes_nothing(client, project, value):
    a = new(client, project, "a")
    r = client.delete(curl(project, a["id"]) + f"?with_labels={value}")
    assert r.status_code == 422 and code(r) == "invalid_request"
    assert len(listing(client, project)) == 1


def test_with_labels_false_behaves_as_default(client, project, used):
    r = client.delete(curl(project, used["cls"]["id"]) + "?with_labels=false")
    assert r.status_code == 409 and code(r) == "class_in_use"


@pytest.mark.parametrize("suffix", ["", "?with_labels=true"])
def test_delete_missing_or_foreign_class_is_404(client, project, suffix):
    other = client.post(
        "/api/projects", json={"name": "Dogs", "type": "detection"}
    ).json()
    foreign = new(client, other, "x")
    assert client.delete(curl(project, MISSING) + suffix).status_code == 404
    assert client.delete(curl(project, foreign["id"]) + suffix).status_code == 404
    assert len(listing(client, other)) == 1


def test_patch_foreign_class_is_404(client, project):
    other = client.post(
        "/api/projects", json={"name": "Dogs", "type": "detection"}
    ).json()
    foreign = new(client, other, "x")
    r = client.patch(curl(project, foreign["id"]), json={"name": "y"})
    assert r.status_code == 404 and code(r) == "not_found"
