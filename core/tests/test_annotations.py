"""Acceptance tests for the Annotations API, derived from docs/api.md."""

import pytest

W, H = 100, 50
MISSING = "01JZZZZZZZZZZZZZZZZZZZZZZZ"


def make_class(client, pid, name="cat", key="1"):
    r = client.post(
        f"/api/projects/{pid}/classes",
        json={"name": name, "color": "#ff0000", "key": key},
    )
    assert r.status_code == 201
    return r.json()["id"]


def make_project(client, add_images, name):
    r = client.post("/api/projects", json={"name": name, "type": "detection"})
    assert r.status_code == 201
    pid = r.json()["id"]
    add_images(r.json(), [(W, H)])
    images = client.get(f"/api/projects/{pid}/images").json()["items"]
    return pid, images[0]["id"]


@pytest.fixture
def setup(client, add_images):
    pid, iid = make_project(client, add_images, "main")
    cid = make_class(client, pid)
    return {"pid": pid, "iid": iid, "cid": cid, "url": f"/api/images/{iid}/annotations"}


def box(cid, sid="b1", x=10, y=5, w=20, h=10):
    return {"id": sid, "class_id": cid, "type": "box", "x": x, "y": y, "w": w, "h": h}


def polygon(cid, sid="p1", points=None):
    pts = [[10, 20], [40, 22], [30, 40]] if points is None else points
    return {"id": sid, "class_id": cid, "type": "polygon", "points": pts}


def point(cid, sid="t1", x=30, y=21):
    return {"id": sid, "class_id": cid, "type": "point", "x": x, "y": y}


def save(client, setup, shapes, version=0):
    r = client.put(setup["url"], json={"version": version, "shapes": shapes})
    assert r.status_code == 200
    return r.json()["version"]


def assert_untouched(client, setup, version, shapes):
    r = client.get(setup["url"])
    assert r.status_code == 200
    assert r.json() == {"version": version, "shapes": shapes}


def assert_error(r, status, code):
    assert r.status_code == status
    assert r.json()["error"]["code"] == code


def test_get_on_image_without_annotations_returns_version_zero_and_no_shapes(
    client, setup
):
    r = client.get(setup["url"])
    assert r.status_code == 200
    assert r.json() == {"version": 0, "shapes": []}


def test_get_on_unknown_image_returns_404_not_found(client, setup):
    r = client.get(f"/api/images/{MISSING}/annotations")
    assert_error(r, 404, "not_found")


def test_put_on_unknown_image_returns_404_not_found(client, setup):
    r = client.put(
        f"/api/images/{MISSING}/annotations", json={"version": 0, "shapes": []}
    )
    assert_error(r, 404, "not_found")


def test_put_answers_200_with_only_the_new_version(client, setup):
    r = client.put(setup["url"], json={"version": 0, "shapes": [box(setup["cid"])]})
    assert r.status_code == 200
    assert r.json() == {"version": 1}


def test_saved_box_polygon_and_point_are_read_back_unchanged(client, setup):
    cid = setup["cid"]
    shapes = [box(cid), polygon(cid), point(cid)]
    version = save(client, setup, shapes)
    assert_untouched(client, setup, version, shapes)


def test_shapes_are_read_back_in_the_order_they_were_saved(client, setup):
    cid = setup["cid"]
    shapes = [point(cid, "z"), box(cid, "a"), polygon(cid, "m"), point(cid, "b")]
    version = save(client, setup, shapes)
    r = client.get(setup["url"])
    assert [s["id"] for s in r.json()["shapes"]] == ["z", "a", "m", "b"]
    assert r.json()["version"] == version


def test_each_successful_put_raises_the_version_by_one(client, setup):
    cid = setup["cid"]
    assert save(client, setup, [box(cid)], version=0) == 1
    assert save(client, setup, [box(cid), point(cid)], version=1) == 2
    assert save(client, setup, [], version=2) == 3
    assert_untouched(client, setup, 3, [])


def test_put_replaces_all_previous_shapes(client, setup):
    cid = setup["cid"]
    save(client, setup, [box(cid, "old1"), point(cid, "old2")])
    version = save(client, setup, [polygon(cid, "new")], version=1)
    assert_untouched(client, setup, version, [polygon(cid, "new")])


def test_put_with_empty_shapes_on_a_fresh_image_is_accepted(client, setup):
    assert save(client, setup, []) == 1
    assert_untouched(client, setup, 1, [])


def test_annotations_of_one_image_do_not_leak_into_another(client, setup, add_images):
    _, iid2 = make_project(client, add_images, "other")
    save(client, setup, [box(setup["cid"])])
    r = client.get(f"/api/images/{iid2}/annotations")
    assert r.json() == {"version": 0, "shapes": []}


def test_put_with_lower_version_returns_409_and_keeps_saved_shapes(client, setup):
    cid = setup["cid"]
    save(client, setup, [box(cid)], version=0)
    save(client, setup, [box(cid), point(cid)], version=1)
    r = client.put(setup["url"], json={"version": 1, "shapes": []})
    assert_error(r, 409, "version_conflict")
    assert_untouched(client, setup, 2, [box(cid), point(cid)])


def test_put_with_version_zero_after_a_save_returns_409(client, setup):
    cid = setup["cid"]
    save(client, setup, [box(cid)])
    r = client.put(setup["url"], json={"version": 0, "shapes": [point(cid)]})
    assert_error(r, 409, "version_conflict")
    assert_untouched(client, setup, 1, [box(cid)])


def test_put_with_version_ahead_of_current_returns_409_and_saves_nothing(client, setup):
    r = client.put(setup["url"], json={"version": 5, "shapes": [box(setup["cid"])]})
    assert_error(r, 409, "version_conflict")
    assert_untouched(client, setup, 0, [])


def test_stale_put_after_two_clients_read_the_same_version_is_rejected(client, setup):
    cid = setup["cid"]
    seen = client.get(setup["url"]).json()["version"]
    save(client, setup, [box(cid, "first")], version=seen)
    r = client.put(setup["url"], json={"version": seen, "shapes": [box(cid, "second")]})
    assert_error(r, 409, "version_conflict")
    assert_untouched(client, setup, 1, [box(cid, "first")])


def test_put_on_unknown_image_with_invalid_body_returns_404_not_found(client, setup):
    r = client.put(f"/api/images/{MISSING}/annotations", json={"shapes": "nope"})
    assert_error(r, 404, "not_found")


def test_put_with_invalid_shape_and_stale_version_returns_422_not_409(client, setup):
    cid = setup["cid"]
    save(client, setup, [box(cid)])
    r = client.put(setup["url"], json={"version": 0, "shapes": [box(cid, w=0)]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 1, [box(cid)])


def test_put_with_missing_version_returns_422(client, setup):
    r = client.put(setup["url"], json={"shapes": [box(setup["cid"])]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


@pytest.mark.parametrize("bad_version", ["0", 0.5, None, [0]])
def test_put_with_non_integer_version_returns_422(client, setup, bad_version):
    r = client.put(setup["url"], json={"version": bad_version, "shapes": []})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_missing_shapes_returns_422(client, setup):
    r = client.put(setup["url"], json={"version": 0})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


@pytest.mark.parametrize("bad_shapes", [None, "box", {"id": "b1"}, 3])
def test_put_with_shapes_that_is_not_a_list_returns_422(client, setup, bad_shapes):
    r = client.put(setup["url"], json={"version": 0, "shapes": bad_shapes})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_empty_object_returns_422(client, setup):
    r = client.put(setup["url"], json={})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_empty_shape_id_returns_422(client, setup):
    r = client.put(setup["url"], json={"version": 0, "shapes": [box(setup["cid"], "")]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_non_string_shape_id_returns_422(client, setup):
    shape = box(setup["cid"])
    shape["id"] = 7
    r = client.put(setup["url"], json={"version": 0, "shapes": [shape]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_missing_shape_id_returns_422(client, setup):
    shape = box(setup["cid"])
    del shape["id"]
    r = client.put(setup["url"], json={"version": 0, "shapes": [shape]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_duplicate_shape_ids_returns_422(client, setup):
    cid = setup["cid"]
    shapes = [box(cid, "same"), point(cid, "same")]
    r = client.put(setup["url"], json={"version": 0, "shapes": shapes})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_unknown_class_id_returns_422(client, setup):
    r = client.put(setup["url"], json={"version": 0, "shapes": [box(MISSING)]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_class_of_another_project_returns_422(client, setup, add_images):
    pid2, _ = make_project(client, add_images, "other")
    foreign = make_class(client, pid2, name="dog", key="2")
    r = client.put(setup["url"], json={"version": 0, "shapes": [box(foreign)]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_missing_class_id_returns_422(client, setup):
    shape = point(setup["cid"])
    del shape["class_id"]
    r = client.put(setup["url"], json={"version": 0, "shapes": [shape]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


@pytest.mark.parametrize(
    "make",
    [
        lambda c: box(c, x=-1),
        lambda c: box(c, y=-1),
        lambda c: box(c, x=W + 1, w=1),
        lambda c: box(c, y=H + 1, h=1),
        lambda c: polygon(c, points=[[0, 0], [10, 10], [-1, 5]]),
        lambda c: polygon(c, points=[[0, 0], [10, 10], [W + 1, 5]]),
        lambda c: polygon(c, points=[[0, 0], [10, 10], [5, H + 1]]),
        lambda c: polygon(c, points=[[0, 0], [10, 10], [5, -1]]),
        lambda c: point(c, x=-1),
        lambda c: point(c, y=-1),
        lambda c: point(c, x=W + 1),
        lambda c: point(c, y=H + 1),
    ],
)
def test_put_with_coordinate_outside_the_image_returns_422(client, setup, make):
    r = client.put(setup["url"], json={"version": 0, "shapes": [make(setup["cid"])]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


@pytest.mark.parametrize(
    "make",
    [
        lambda c: box(c, x=90, w=20),
        lambda c: box(c, y=40, h=20),
        lambda c: box(c, x=0, y=0, w=W + 1, h=H),
        lambda c: box(c, x=0, y=0, w=W, h=H + 1),
        lambda c: box(c, x=W, y=0, w=1, h=1),
    ],
)
def test_put_with_box_that_overflows_the_image_returns_422(client, setup, make):
    r = client.put(setup["url"], json={"version": 0, "shapes": [make(setup["cid"])]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_box_covering_the_whole_image_is_accepted(client, setup):
    shapes = [box(setup["cid"], x=0, y=0, w=W, h=H)]
    version = save(client, setup, shapes)
    assert_untouched(client, setup, version, shapes)


def test_coordinates_equal_to_width_and_height_are_accepted(client, setup):
    cid = setup["cid"]
    shapes = [
        point(cid, "t0", x=0, y=0),
        point(cid, "t1", x=W, y=H),
        polygon(cid, "p1", points=[[0, 0], [W, 0], [W, H]]),
        box(cid, "b1", x=W - 1, y=H - 1, w=1, h=1),
    ]
    version = save(client, setup, shapes)
    assert_untouched(client, setup, version, shapes)


def test_decimal_coordinates_inside_the_image_are_accepted(client, setup):
    shapes = [point(setup["cid"], x=10.5, y=20.25)]
    version = save(client, setup, shapes)
    assert_untouched(client, setup, version, shapes)


@pytest.mark.parametrize("bad", ["10", None, True])
def test_put_with_non_numeric_coordinate_returns_422(client, setup, bad):
    r = client.put(
        setup["url"], json={"version": 0, "shapes": [point(setup["cid"], x=bad)]}
    )
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


@pytest.mark.parametrize("bad", [0, -5])
@pytest.mark.parametrize("field", ["w", "h"])
def test_put_with_box_size_not_greater_than_zero_returns_422(client, setup, field, bad):
    shape = box(setup["cid"])
    shape[field] = bad
    r = client.put(setup["url"], json={"version": 0, "shapes": [shape]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


@pytest.mark.parametrize("points", [[], [[1, 1]], [[1, 1], [5, 5]]])
def test_put_with_polygon_of_fewer_than_three_points_returns_422(client, setup, points):
    r = client.put(
        setup["url"],
        json={"version": 0, "shapes": [polygon(setup["cid"], points=points)]},
    )
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_polygon_with_exactly_three_points_is_accepted(client, setup):
    shapes = [polygon(setup["cid"])]
    version = save(client, setup, shapes)
    assert_untouched(client, setup, version, shapes)


@pytest.mark.parametrize(
    "make",
    [
        lambda c: {**box(c), "extra": 1},
        lambda c: {**polygon(c), "extra": "x"},
        lambda c: {**point(c), "extra": None},
        lambda c: {**point(c), "w": 5},
        lambda c: {**point(c), "points": [[1, 1], [2, 2], [3, 3]]},
        lambda c: {**box(c), "points": [[1, 1], [2, 2], [3, 3]]},
        lambda c: {**polygon(c), "x": 1},
        lambda c: {**polygon(c), "h": 1},
    ],
)
def test_put_with_unknown_or_foreign_field_on_a_shape_returns_422(client, setup, make):
    r = client.put(setup["url"], json={"version": 0, "shapes": [make(setup["cid"])]})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_put_with_one_invalid_shape_among_valid_ones_saves_none_of_them(client, setup):
    cid = setup["cid"]
    shapes = [box(cid, "ok1"), point(cid, "ok2"), box(cid, "bad", w=0)]
    r = client.put(setup["url"], json={"version": 0, "shapes": shapes})
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 0, [])


def test_rejected_put_after_a_save_leaves_the_saved_version_and_shapes(client, setup):
    cid = setup["cid"]
    save(client, setup, [box(cid)])
    r = client.put(
        setup["url"], json={"version": 1, "shapes": [box(cid), point(cid, x=-3)]}
    )
    assert_error(r, 422, "invalid_request")
    assert_untouched(client, setup, 1, [box(cid)])
    assert save(client, setup, [point(cid)], version=1) == 2


def test_deleting_a_class_used_by_a_saved_shape_returns_409_class_in_use(client, setup):
    cid = setup["cid"]
    save(client, setup, [box(cid)])
    r = client.delete(f"/api/projects/{setup['pid']}/classes/{cid}")
    assert_error(r, 409, "class_in_use")
    assert_untouched(client, setup, 1, [box(cid)])


def test_deleting_an_unused_class_still_returns_204(client, setup):
    other = make_class(client, setup["pid"], name="dog", key="2")
    save(client, setup, [box(setup["cid"])])
    r = client.delete(f"/api/projects/{setup['pid']}/classes/{other}")
    assert r.status_code == 204
