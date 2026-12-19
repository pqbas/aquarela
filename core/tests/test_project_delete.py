import os
import sqlite3
import time
from pathlib import Path

import pytest


def create(client, name="Cats"):
    r = client.post("/api/projects", json={"name": name, "type": "detection"})
    assert r.status_code == 201
    return r.json()


def test_delete_sends_the_owned_folder_with_its_files_to_the_trash(client, trash):
    project = create(client)
    folder = Path(project["path"])
    (folder / "a.jpg").write_bytes(b"pixels")
    client.post(
        f"/api/projects/{project['id']}/classes",
        json={"name": "cat", "color": "#e86a92"},
    )
    assert client.delete(f"/api/projects/{project['id']}").status_code == 204
    assert client.get(f"/api/projects/{project['id']}").status_code == 404
    assert client.get(f"/api/projects/{project['id']}/classes").status_code == 404
    assert client.get("/api/projects").json() == []
    assert not folder.exists()
    [entry] = trash()
    assert entry.name == "Cats" and (entry / "a.jpg").read_bytes() == b"pixels"
    assert client.delete(f"/api/projects/{project['id']}").status_code == 404


def test_the_name_and_folder_can_be_used_again_after_a_delete(client):
    first = create(client)
    client.delete(f"/api/projects/{first['id']}")
    assert create(client)["path"] == first["path"]


@pytest.mark.parametrize("where", ["elsewhere", "inside_the_root"])
def test_a_folder_the_user_already_had_is_left_untouched(
    client, trash, db_path, tmp_path, projects_dir, where
):
    folder = (tmp_path / "mine") if where == "elsewhere" else projects_dir / "old"
    folder.mkdir(parents=True)
    (folder / "a.jpg").write_bytes(b"pixels")
    now = int(time.time() * 1000)
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO projects (id, name, type, root_path, owns_folder, created_at, updated_at) "
        "VALUES ('old1', 'Old', 'detection', ?, 0, ?, ?)",
        (str(folder.resolve()), now, now),
    )
    con.commit()
    con.close()
    assert client.delete("/api/projects/old1").status_code == 204
    assert client.get("/api/projects/old1").status_code == 404
    assert (folder / "a.jpg").read_bytes() == b"pixels"
    assert trash() == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores permissions")
def test_a_failed_move_is_storage_error_and_deletes_nothing(
    client, trash, projects_dir
):
    project = create(client)
    folder = Path(project["path"])
    (folder / "a.jpg").write_bytes(b"pixels")
    projects_dir.chmod(0o500)
    try:
        r = client.delete(f"/api/projects/{project['id']}")
        assert r.status_code == 500
        assert r.json()["error"]["code"] == "storage_error"
        assert client.get(f"/api/projects/{project['id']}").status_code == 200
        assert (folder / "a.jpg").read_bytes() == b"pixels"
        assert trash() == []
    finally:
        projects_dir.chmod(0o700)
    assert client.delete(f"/api/projects/{project['id']}").status_code == 204
    assert not folder.exists()
