"""Acceptance tests for polygons and shape rules per project type, from docs/api.md."""

import json
import sqlite3

import pytest

W, H = 100, 50
TYPES = ["detection", "segmentation", "classification"]
ACCEPTS = {"detection": "box", "segmentation": "polygon", "classification": None}
TRIANGLE = [[10, 20], [40, 22], [30, 40]]


def shape_of(kind, cid, sid="s1", points=None):
    base = {"id": sid, "class_id": cid, "type": kind}
    if kind == "box":
        return base | {"x": 10, "y": 5, "w": 20, "h": 10}
    if kind == "polygon":
        return base | {"points": TRIANGLE if points is None else points}
    return base | {"x": 30, "y": 21}


def polygon(cid, points=None, sid="p1"):
    return shape_of("polygon", cid, sid, points)


@pytest.fixture
def make(client, add_images):
    def build(kind, name=None):
        r = client.post("/api/projects", json={"name": name or kind, "type": kind})
        assert r.status_code == 201
        project = r.json()
        add_images(project, [(W, H)])
        pid = project["id"]
        iid = client.get(f"/api/projects/{pid}/images").json()["items"][0]["id"]
        r = client.post(
            f"/api/projects/{pid}/classes",
            json={"name": "cat", "color": "#ff0000", "key": "1"},
        )
        assert r.status_code == 201
        return {
            "pid": pid,
            "iid": iid,
            "cid": r.json()["id"],
            "url": f"/api/images/{iid}/annotations",
        }

    return build


@pytest.fixture
def seg(make):
    return make("segmentation")


def put(client, ctx, shapes, version=0):
    return client.put(ctx["url"], json={"version": version, "shapes": shapes})


def assert_state(client, ctx, version, shapes):
    r = client.get(ctx["url"])
    assert r.status_code == 200
    assert r.json() == {"version": version, "shapes": shapes}


def assert_rejected(client, ctx, shapes, version=0, saved=(0, [])):
    r = put(client, ctx, shapes, version)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"
    assert_state(client, ctx, *saved)


@pytest.mark.parametrize("kind", ["box", "polygon", "point"])
@pytest.mark.parametrize("project_type", TYPES)
def test_each_project_type_accepts_only_its_own_shape(client, make, project_type, kind):
    ctx = make(project_type)
    shape = shape_of(kind, ctx["cid"])
    if ACCEPTS[project_type] == kind:
        r = put(client, ctx, [shape])
        assert r.status_code == 200 and r.json() == {"version": 1}
        assert_state(client, ctx, 1, [shape])
    else:
        assert_rejected(client, ctx, [shape])


@pytest.mark.parametrize("project_type", TYPES)
def test_empty_shapes_are_accepted_in_every_project_type(client, make, project_type):
    ctx = make(project_type)
    r = put(client, ctx, [])
    assert r.status_code == 200 and r.json() == {"version": 1}
    assert_state(client, ctx, 1, [])


@pytest.mark.parametrize("count", [3, 1000])
def test_polygon_with_three_to_one_thousand_points_is_accepted(client, seg, count):
    points = [[i % 101, i % 51] for i in range(count)]
    shapes = [polygon(seg["cid"], points)]
    assert put(client, seg, shapes).status_code == 200
    assert_state(client, seg, 1, shapes)


@pytest.mark.parametrize("count", [0, 1, 2, 1001])
def test_polygon_outside_three_to_one_thousand_points_is_rejected(client, seg, count):
    points = [[i % 101, i % 51] for i in range(count)]
    assert_rejected(client, seg, [polygon(seg["cid"], points)])


def test_polygon_coordinates_on_the_image_edges_are_accepted(client, seg):
    shapes = [polygon(seg["cid"], [[0, 0], [W, 0], [W, H], [0, H]])]
    assert put(client, seg, shapes).status_code == 200
    assert_state(client, seg, 1, shapes)


@pytest.mark.parametrize("point", [[-1, 5], [5, -1], [W + 1, 5], [5, H + 1]])
def test_polygon_coordinate_outside_the_image_is_rejected(client, seg, point):
    assert_rejected(client, seg, [polygon(seg["cid"], [[0, 0], [10, 10], point])])


@pytest.mark.parametrize("bad", ["10", None, True, False, [1], {"a": 1}])
def test_polygon_coordinate_that_is_not_a_number_is_rejected(client, seg, bad):
    assert_rejected(client, seg, [polygon(seg["cid"], [[0, 0], [10, 10], [bad, 5]])])


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_polygon_coordinate_that_is_not_finite_is_rejected(client, seg, bad):
    body = {"version": 0, "shapes": [polygon(seg["cid"], [[0, 0], [10, 10], [bad, 5]])]}
    r = client.put(
        seg["url"],
        content=json.dumps(body),
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 422
    assert_state(client, seg, 0, [])


@pytest.mark.parametrize("pair", [[], [1], [1, 2, 3], "ab", None, 7, {"x": 1, "y": 2}])
def test_polygon_point_that_is_not_a_pair_is_rejected(client, seg, pair):
    assert_rejected(client, seg, [polygon(seg["cid"], [[0, 0], [10, 10], pair])])


@pytest.mark.parametrize("points", [None, "abc", 5, {"0": [1, 2]}])
def test_polygon_points_that_is_not_a_list_is_rejected(client, seg, points):
    shape = polygon(seg["cid"])
    shape["points"] = points
    assert_rejected(client, seg, [shape])


@pytest.mark.parametrize(
    "change",
    [
        {"extra": 1},
        {"extra": None},
        {"x": 1},
        {"y": 1},
        {"w": 1},
        {"h": 1},
        {"name": "a"},
    ],
)
def test_polygon_with_extra_field_is_rejected(client, seg, change):
    assert_rejected(client, seg, [polygon(seg["cid"]) | change])


@pytest.mark.parametrize("field", ["id", "class_id", "type", "points"])
def test_polygon_with_missing_or_null_field_is_rejected(client, seg, field):
    missing = polygon(seg["cid"])
    del missing[field]
    assert_rejected(client, seg, [missing])
    assert_rejected(client, seg, [polygon(seg["cid"]) | {field: None}])


@pytest.mark.parametrize(
    "points",
    [
        [[1, 1], [1, 1], [5, 5], [9, 1]],
        [[1, 1], [5, 5], [9, 1], [9, 1]],
        [[1, 1], [5, 5], [9, 1], [1, 1]],
        [[1, 1], [1.0, 1.0], [5, 5], [9, 1]],
        [[2.5, 3], [5, 5], [9, 1], [2.5, 3.0]],
    ],
)
def test_polygon_with_consecutive_equal_points_is_rejected(client, seg, points):
    assert_rejected(client, seg, [polygon(seg["cid"], points)])


@pytest.mark.parametrize(
    "points",
    [
        [[1, 1], [5, 5], [1, 1], [9, 9]],
        [[0, 0], [5, 5], [10, 10]],
        [[3, 3], [3, 3.5], [3, 4], [3, 3.5]],
        [[0, 0], [10, 10], [10, 0], [0, 10]],
    ],
)
def test_polygon_with_repeated_collinear_zero_area_or_crossing_points_is_accepted(
    client, seg, points
):
    shapes = [polygon(seg["cid"], points)]
    assert put(client, seg, shapes).status_code == 200
    assert_state(client, seg, 1, shapes)


def test_rejected_polygon_save_keeps_saved_shapes_and_version(client, seg):
    cid = seg["cid"]
    good = [polygon(cid, sid="keep")]
    assert put(client, seg, good).status_code == 200
    bad = [polygon(cid, sid="ok2"), polygon(cid, [[0, 0], [1, 1]], sid="bad")]
    assert_rejected(client, seg, bad, version=1, saved=(1, good))
    assert put(client, seg, [polygon(cid, sid="next")], version=1).json() == {
        "version": 2
    }


def test_invalid_polygon_with_stale_version_is_422_not_409(client, seg):
    assert put(client, seg, []).status_code == 200
    bad = [polygon(seg["cid"], [[0, 0], [1, 1]])]
    assert_rejected(client, seg, bad, version=0, saved=(1, []))


LEGACY = [
    ("segmentation", "box"),
    ("segmentation", "point"),
    ("detection", "polygon"),
    ("detection", "point"),
    ("classification", "box"),
    ("classification", "polygon"),
    ("classification", "point"),
]
SEEDED_VERSION = 4


@pytest.fixture(params=LEGACY, ids=[f"{t}-{k}" for t, k in LEGACY])
def legacy(request, make, db_path):
    project_type, kind = request.param
    ctx = make(project_type)
    stored = [shape_of(kind, ctx["cid"], sid="old")]
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO annotations (image_id, version, shapes, updated_at) "
        "VALUES (?, ?, ?, 0)",
        (ctx["iid"], SEEDED_VERSION, json.dumps(stored)),
    )
    con.commit()
    con.close()
    return ctx | {"stored": stored}


def test_stored_incompatible_shape_is_returned_by_get(client, legacy):
    assert_state(client, legacy, SEEDED_VERSION, legacy["stored"])


def test_stored_incompatible_shape_is_returned_by_include_shapes(client, legacy):
    r = client.get(f"/api/projects/{legacy['pid']}/images?include=shapes")
    assert r.status_code == 200
    assert r.json()["items"][0]["shapes"] == legacy["stored"]


def test_stored_incompatible_shape_is_counted_in_its_class(client, legacy):
    r = client.get(f"/api/projects/{legacy['pid']}/classes")
    assert [c["shapes"] for c in r.json()] == [1]


def test_stored_incompatible_shape_makes_its_class_in_use(client, legacy):
    r = client.delete(f"/api/projects/{legacy['pid']}/classes/{legacy['cid']}")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "class_in_use"
    assert r.json()["error"]["details"] == {"shapes": 1, "images": 1}


def test_delete_class_with_labels_removes_stored_incompatible_shape(client, legacy):
    url = f"/api/projects/{legacy['pid']}/classes/{legacy['cid']}"
    assert client.delete(url + "?with_labels=true").status_code == 204
    assert_state(client, legacy, SEEDED_VERSION + 1, [])


@pytest.mark.parametrize("sid", ["old", "renamed"])
def test_put_containing_a_stored_incompatible_shape_is_rejected(client, legacy, sid):
    shape = legacy["stored"][0] | {"id": sid}
    assert_rejected(
        client,
        legacy,
        [shape],
        version=SEEDED_VERSION,
        saved=(SEEDED_VERSION, legacy["stored"]),
    )


def test_put_with_empty_shapes_clears_stored_incompatible_shapes(client, legacy):
    r = put(client, legacy, [], version=SEEDED_VERSION)
    assert r.status_code == 200 and r.json() == {"version": SEEDED_VERSION + 1}
    assert_state(client, legacy, SEEDED_VERSION + 1, [])
