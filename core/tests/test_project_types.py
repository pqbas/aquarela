import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

import aquarela.db
from aquarela.main import app

TYPES = ["detection", "segmentation", "classification"]


def create(client, name="Cats", **extra):
    return client.post("/api/projects", json={"name": name, **extra})


def folders(projects_dir):
    return (
        []
        if not projects_dir.exists()
        else sorted(p.name for p in projects_dir.iterdir())
    )


@pytest.mark.parametrize("kind", TYPES)
def test_the_three_types_are_accepted_and_echoed(client, kind):
    r = create(client, type=kind)
    assert r.status_code == 201
    assert r.json()["type"] == kind


def test_create_response_has_the_documented_fields(client):
    created = create(client, type="detection").json()
    assert set(created) == {"id", "name", "type", "path", "created_at", "updated_at"}


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"type": None},
        {"type": ""},
        {"type": 1},
        {"type": True},
        {"type": ["detection"]},
        {"type": {"v": "detection"}},
        {"type": "Detection"},
        {"type": "DETECTION"},
        {"type": " detection"},
        {"type": "detection "},
        {"type": " detection "},
        {"type": "det ection"},
        {"type": "keypoints"},
        {"type": "detection\n"},
    ],
)
def test_invalid_type_is_422_and_creates_nothing(client, projects_dir, extra):
    r = create(client, **extra)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"
    assert client.get("/api/projects").json() == []
    assert folders(projects_dir) == []


def test_type_without_name_is_422(client, projects_dir):
    r = client.post("/api/projects", json={"type": "detection"})
    assert r.status_code == 422
    assert folders(projects_dir) == []


@pytest.mark.parametrize("name", ["cats", "CATS", " Cats "])
def test_invalid_type_beats_name_taken(client, projects_dir, name):
    create(client, type="detection")
    r = create(client, name, type="Detection")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"
    assert folders(projects_dir) == ["Cats"]


def test_missing_type_beats_name_taken(client):
    create(client, type="detection")
    assert create(client).status_code == 422


def test_name_taken_with_a_valid_type_is_409_and_creates_nothing(client, projects_dir):
    create(client, type="detection")
    r = create(client, "CATS", type="segmentation")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "name_taken"
    assert len(client.get("/api/projects").json()) == 1
    assert folders(projects_dir) == ["Cats"]


def test_blank_name_with_a_valid_type_is_422(client, projects_dir):
    assert create(client, "  ", type="detection").status_code == 422
    assert folders(projects_dir) == []


@pytest.mark.parametrize("kind", TYPES)
def test_type_is_identical_in_create_list_detail_and_rename(client, kind):
    created = create(client, type=kind).json()
    listed = client.get("/api/projects").json()
    detail = client.get(f"/api/projects/{created['id']}").json()
    renamed = client.patch(f"/api/projects/{created['id']}", json={"name": "Dogs"})
    assert renamed.status_code == 200
    assert [
        created["type"],
        listed[0]["type"],
        detail["type"],
        renamed.json()["type"],
    ] == [kind] * 4
    after = client.get(f"/api/projects/{created['id']}").json()
    assert after["type"] == kind


def test_each_project_keeps_its_own_type_in_the_list(client):
    for name, kind in zip(["A", "B", "C"], TYPES):
        create(client, name, type=kind)
    listed = client.get("/api/projects").json()
    assert [(p["name"], p["type"]) for p in listed] == list(zip(["A", "B", "C"], TYPES))


@pytest.mark.parametrize(
    "body",
    [
        {"type": "detection"},
        {"type": "segmentation"},
        {"type": "classification"},
        {"type": "bogus"},
        {"type": None},
        {"name": "Dogs", "type": "detection"},
        {"name": "Dogs", "type": "segmentation"},
        {"name": "Dogs", "type": "bogus"},
    ],
)
def test_patch_rejects_any_type_and_changes_nothing(client, projects_dir, body):
    created = create(client, type="detection").json()
    r = client.patch(f"/api/projects/{created['id']}", json=body)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"
    after = client.get(f"/api/projects/{created['id']}").json()
    assert after["name"] == "Cats"
    assert after["type"] == "detection"
    assert after["updated_at"] == created["updated_at"]
    assert folders(projects_dir) == ["Cats"]


def test_patch_type_equal_to_the_current_one_is_still_422(client):
    created = create(client, type="segmentation").json()
    r = client.patch(
        f"/api/projects/{created['id']}", json={"name": "Dogs", "type": "segmentation"}
    )
    assert r.status_code == 422
    assert client.get(f"/api/projects/{created['id']}").json()["name"] == "Cats"


@pytest.mark.parametrize(
    "body",
    [
        {"type": "detection"},
        {"name": "Dogs", "type": "segmentation"},
        {"type": "bogus"},
        {},
    ],
)
def test_patch_unknown_project_is_404_before_validation(client, body):
    r = client.patch("/api/projects/nope", json=body)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_patch_with_type_beats_name_taken(client):
    create(client, "Dogs", type="detection")
    created = create(client, type="detection").json()
    r = client.patch(
        f"/api/projects/{created['id']}", json={"name": "dogs", "type": "detection"}
    )
    assert r.status_code == 422


def test_patch_name_taken_leaves_updated_at_unchanged(client):
    create(client, "Dogs", type="detection")
    created = create(client, type="classification").json()
    r = client.patch(f"/api/projects/{created['id']}", json={"name": "DOGS"})
    assert r.status_code == 409
    after = client.get(f"/api/projects/{created['id']}").json()
    assert after["updated_at"] == created["updated_at"]
    assert after["type"] == "classification"


def test_patch_empty_body_is_422_and_leaves_updated_at(client):
    created = create(client, type="detection").json()
    assert client.patch(f"/api/projects/{created['id']}", json={}).status_code == 422
    assert (
        client.get(f"/api/projects/{created['id']}").json()["updated_at"]
        == created["updated_at"]
    )


def test_patch_with_a_path_is_still_422(client):
    created = create(client, type="detection").json()
    r = client.patch(
        f"/api/projects/{created['id']}", json={"name": "Dogs", "path": "/tmp/x"}
    )
    assert r.status_code == 422


@pytest.mark.parametrize("kind", ["segmentation", "classification"])
def test_a_box_is_accepted_in_any_project_type(client, add_images, kind):
    project = create(client, type=kind).json()
    add_images(project, [(100, 50)])
    iid = client.get(f"/api/projects/{project['id']}/images").json()["items"][0]["id"]
    cid = client.post(
        f"/api/projects/{project['id']}/classes",
        json={"name": "cat", "color": "#ff0000", "key": "1"},
    ).json()["id"]
    shape = {
        "id": "b1",
        "class_id": cid,
        "type": "box",
        "x": 10,
        "y": 5,
        "w": 20,
        "h": 10,
    }
    r = client.put(
        f"/api/images/{iid}/annotations", json={"version": 0, "shapes": [shape]}
    )
    assert r.status_code == 200
    assert client.get(f"/api/images/{iid}/annotations").json()["shapes"] == [shape]


@pytest.fixture
def old_database(tmp_path):
    db = tmp_path / "old.db"
    url = f"sqlite:///{db}"
    cfg = Config()
    cfg.set_main_option(
        "script_location", str(Path(aquarela.db.__file__).parent / "migrations")
    )
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0002")
    con = sqlite3.connect(db)
    assert "type" not in [r[1] for r in con.execute("PRAGMA table_info(projects)")]
    return db, url, cfg, con


def test_migration_turns_existing_projects_into_detection(
    old_database, projects_dir, trash, monkeypatch
):
    db, url, cfg, con = old_database
    folder = projects_dir / "Old"
    folder.mkdir(parents=True)
    rows = [
        ("01JAAAAAAAAAAAAAAAAAAAAAAA", "Old", str(folder), 1000, 2000),
        (
            "01JBBBBBBBBBBBBBBBBBBBBBBB",
            "Older",
            str(projects_dir / "Older"),
            1500,
            2500,
        ),
    ]
    con.executemany(
        "INSERT INTO projects (id, name, root_path, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    con.execute(
        "INSERT INTO images (id, project_id, rel_path, width, height, created_at, updated_at) "
        "VALUES ('01JIIIIIIIIIIIIIIIIIIIIIII', ?, 'a.png', 10, 20, 1, 1)",
        (rows[0][0],),
    )
    con.commit()
    con.close()

    command.upgrade(cfg, "head")

    check = sqlite3.connect(db)
    assert [r[0] for r in check.execute("SELECT type FROM projects ORDER BY id")] == [
        "detection"
    ] * 2
    with pytest.raises(sqlite3.IntegrityError):
        check.execute(
            "INSERT INTO projects (id, name, type, root_path, created_at, updated_at) "
            "VALUES ('x', 'X', 'bogus', '/x', 1, 1)"
        )
    with pytest.raises(sqlite3.IntegrityError):
        check.execute(
            "INSERT INTO projects (id, name, root_path, created_at, updated_at) "
            "VALUES ('y', 'Y', '/y', 1, 1)"
        )
    check.close()

    monkeypatch.setenv("AQUARELA_DATABASE_URL", url)
    with TestClient(app, base_url="http://localhost") as client:
        listed = client.get("/api/projects").json()
        assert [(p["id"], p["name"], p["path"], p["type"]) for p in listed] == [
            (rows[0][0], "Old", str(folder), "detection"),
            (rows[1][0], "Older", str(projects_dir / "Older"), "detection"),
        ]
        assert [p["created_at"] for p in listed] == [1000, 1500]
        assert [p["updated_at"] for p in listed] == [2000, 2500]
        detail = client.get(f"/api/projects/{rows[0][0]}").json()
        assert detail["type"] == "detection"
        assert detail["image_counts"]["todo"] == 1
        items = client.get(f"/api/projects/{rows[0][0]}/images").json()["items"]
        assert [i["id"] for i in items] == ["01JIIIIIIIIIIIIIIIIIIIIIII"]
        created = create(client, "New", type="classification")
        assert created.status_code == 201
        assert created.json()["type"] == "classification"


def test_migration_on_an_empty_database_leaves_no_projects(old_database, monkeypatch):
    _db, url, cfg, con = old_database
    con.close()
    command.upgrade(cfg, "head")
    monkeypatch.setenv("AQUARELA_DATABASE_URL", url)
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/api/projects").json() == []
