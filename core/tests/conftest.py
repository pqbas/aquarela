import itertools
import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from gazerbeam.main import app

image_ids = itertools.count(1)


@pytest.fixture
def projects_dir(tmp_path, monkeypatch):
    path = tmp_path / "projects"
    monkeypatch.setenv("GAZERBEAM_PROJECTS_DIR", str(path))
    return path


@pytest.fixture
def trash(tmp_path, monkeypatch):
    path = tmp_path / "trash"
    path.mkdir()
    monkeypatch.setenv("GAZERBEAM_TRASH_DIR", str(path))
    return lambda: sorted(path.iterdir())


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def client(db_path, projects_dir, trash, monkeypatch):
    monkeypatch.setenv("GAZERBEAM_DATABASE_URL", f"sqlite:///{db_path}")
    with TestClient(app, base_url="http://localhost") as c:
        yield c


@pytest.fixture
def add_images(db_path):
    def add(project, sizes, prefix="img"):
        folder = Path(project["path"])
        now = int(time.time() * 1000)
        con = sqlite3.connect(db_path)
        for i, (w, h) in enumerate(sizes):
            name = f"{prefix}{i}.png"
            Image.new("RGB", (w, h), "red").save(folder / name)
            con.execute(
                "INSERT INTO images (id, project_id, rel_path, width, height, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (f"01K{next(image_ids):023d}", project["id"], name, w, h, now, now),
            )
        con.commit()
        con.close()

    return add


@pytest.fixture
def project(client):
    r = client.post("/api/projects", json={"name": "Cats", "type": "detection"})
    assert r.status_code == 201
    return r.json()
