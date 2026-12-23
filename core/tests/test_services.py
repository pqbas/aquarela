"""Business rules of the service layer, run against in-memory fakes."""

import pytest
from fakes import FakeUnitOfWork

from telescope.features.annotations import service as annotations
from telescope.features.classes import service as classes
from telescope.features.images import service as images
from telescope.features.images.domain import Image
from telescope.features.projects import service as projects
from telescope.shared.errors import (
    ClassInUse,
    InvalidInput,
    NameTaken,
    NotFound,
    VersionConflict,
)


@pytest.fixture
def uow():
    return FakeUnitOfWork()


@pytest.fixture
def pid(uow, tmp_path, monkeypatch):
    monkeypatch.setenv("TELESCOPE_PROJECTS_DIR", str(tmp_path / "projects"))
    project = projects.create_project(uow, "Cats")
    with uow:
        for i, name in enumerate(("a.png", "b.png")):
            uow.images.add(Image(f"i{i}", project.id, name, 10, 5, "todo", 1, 1))
        uow.commit()
    return project.id


def test_create_project_makes_its_folder_and_keeps_names_unique(uow, pid, tmp_path):
    page = images.list_images(uow, pid, None, None, 10)
    assert sorted(i.name for i in page.items) == ["a.png", "b.png"]
    assert projects.project_detail(uow, pid)[1]["todo"] == 2
    assert projects.get_project(uow, pid).owns_folder
    assert (tmp_path / "projects" / "Cats").is_dir()
    with pytest.raises(NameTaken):
        projects.create_project(uow, "CATS")
    assert sorted(p.name for p in (tmp_path / "projects").iterdir()) == ["Cats"]


def test_classes_are_added_moved_and_kept_unique(uow, pid):
    a, b, c = (classes.create_class(uow, pid, n, "#000000", None) for n in "abc")
    assert [a.position, b.position, c.position] == [0, 1, 2]
    classes.update_class(uow, pid, c.id, {"name": "z"}, position=0)
    assert [x.name for x in classes.list_classes(uow, pid)] == ["z", "a", "b"]
    with pytest.raises(NameTaken):
        classes.update_class(uow, pid, a.id, {"name": "b"})
    with pytest.raises(NotFound):
        classes.update_class(uow, "other", a.id, {})


def test_shapes_are_checked_then_saved_with_versions(uow, pid):
    cls = classes.create_class(uow, pid, "cat", "#000000", "1")
    iid = images.list_images(uow, pid, None, None, 1).items[0].id
    box = {"id": "s1", "class_id": cls.id, "type": "box", "x": 0, "y": 0}
    with pytest.raises(InvalidInput, match="outside"):
        annotations.save_annotations(uow, iid, 0, [box | {"w": 11, "h": 1}])
    with pytest.raises(InvalidInput, match="unique"):
        annotations.save_annotations(uow, iid, 0, [box | {"w": 1, "h": 1}] * 2)
    saved = annotations.save_annotations(uow, iid, 0, [box | {"w": 1, "h": 1}])
    assert saved.version == 1
    with pytest.raises(VersionConflict):
        annotations.save_annotations(uow, iid, 0, [])
    with pytest.raises(ClassInUse):
        classes.delete_class(uow, pid, cls.id)


def test_change_status_validates_and_commits(uow, pid):
    iid = images.list_images(uow, pid, None, None, 1).items[0].id
    before = uow.commits
    assert images.change_status(uow, iid, "done").status == "done"
    assert uow.commits == before + 1
    with pytest.raises(InvalidInput):
        images.change_status(uow, iid, "lost")
