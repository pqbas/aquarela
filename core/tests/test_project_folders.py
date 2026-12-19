import os
from pathlib import Path

import pytest


def create(client, name):
    return client.post("/api/projects", json={"name": name, "type": "detection"})


@pytest.mark.parametrize(
    "name, folder",
    [
        ("Cats", "Cats"),
        ("Gatos ñandú", "Gatos ñandú"),
        ('a/b\\c:d*e?f"g<h>i|j', "a-b-c-d-e-f-g-h-i-j"),
        ("a\tb\x07c", "a-b-c"),
        ("..hidden..", "hidden"),
        ("../escape", "-escape"),
        ("...", "project"),
        ("CON", "project"),
        ("COM1", "project"),
        ("con", "project"),
        ("Nul.v2", "project"),
        ("Console", "Console"),
        ("x" * 99 + " y", "x" * 99),
        ("x" * 150, "x" * 100),
    ],
)
def test_folder_is_named_after_the_project(client, projects_dir, name, folder):
    r = create(client, name)
    assert r.status_code == 201
    path = Path(r.json()["path"])
    assert path == (projects_dir / folder).resolve()
    assert path.is_dir() and path.parent == projects_dir.resolve()


def test_the_projects_root_is_created_when_missing(client, projects_dir):
    assert not projects_dir.exists()
    assert create(client, "Cats").status_code == 201
    assert projects_dir.is_dir()


def test_an_existing_folder_or_file_is_never_reused(client, projects_dir):
    (projects_dir / "Cats").mkdir(parents=True)
    (projects_dir / "Cats" / "mine.txt").write_text("keep")
    (projects_dir / "Notes").write_text("keep")
    cats = create(client, "Cats").json()
    notes = create(client, "Notes").json()
    assert Path(cats["path"]) == (projects_dir / "Cats 2").resolve()
    assert Path(notes["path"]) == (projects_dir / "Notes 2").resolve()
    assert (projects_dir / "Cats" / "mine.txt").read_text() == "keep"
    assert (projects_dir / "Notes").read_text() == "keep"


def test_names_that_give_the_same_folder_get_numbered_folders(client, projects_dir):
    paths = [create(client, n).json()["path"] for n in ("a/b", "a:b", "a|b")]
    assert [Path(p).name for p in paths] == ["a-b", "a-b 2", "a-b 3"]


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores permissions")
def test_unwritable_root_is_storage_error_and_leaves_no_project(client, projects_dir):
    projects_dir.mkdir()
    projects_dir.chmod(0o500)
    try:
        r = create(client, "Cats")
        assert r.status_code == 500
        assert r.json()["error"]["code"] == "storage_error"
        assert client.get("/api/projects").json() == []
    finally:
        projects_dir.chmod(0o700)
    again = create(client, "Cats")
    assert again.status_code == 201
    assert Path(again.json()["path"]).name == "Cats"


def test_a_root_that_is_a_file_is_storage_error(client, projects_dir):
    projects_dir.write_text("not a folder")
    r = create(client, "Cats")
    assert r.status_code == 500 and r.json()["error"]["code"] == "storage_error"
    assert client.get("/api/projects").json() == []
