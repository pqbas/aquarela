"""The SQL adapters against a migrated SQLite file."""

import pytest

from telescope.db.engine import make_engine, migrate
from telescope.db.uow import SqlUnitOfWork
from telescope.features.annotations.domain import Annotations
from telescope.features.classes.domain import LabelClass
from telescope.features.images.domain import Image
from telescope.features.projects.domain import Project
from telescope.shared.errors import KeyTaken, NameTaken, NotFound, VersionConflict


@pytest.fixture
def uow(tmp_path):
    url = f"sqlite:///{tmp_path / 'repo.db'}"
    migrate(url)
    engine = make_engine(url)
    with SqlUnitOfWork(engine) as uow:
        uow.projects.add(Project("p1", "Cats", "/cats", 1, 1))
        uow.commit()
    yield SqlUnitOfWork(engine)
    engine.dispose()


def test_rollback_without_commit_and_not_found(uow):
    with uow:
        uow.projects.delete("p1")
    with uow:
        assert uow.projects.get("p1").path == "/cats"
        with pytest.raises(NotFound):
            uow.projects.get("nope")


def test_classes_detect_name_and_key_conflicts(uow):
    with uow:
        uow.classes.add(LabelClass("c1", "p1", "a", "#000000", "1", 0))
        with pytest.raises(NameTaken):
            uow.classes.add(LabelClass("c2", "p1", "a", "#000000", None, 1))
        with pytest.raises(KeyTaken):
            uow.classes.add(LabelClass("c2", "p1", "b", "#000000", "1", 1))
        uow.classes.add(LabelClass("c2", "p1", "b", "#000000", None, 1))
        uow.classes.update(LabelClass("c2", "p1", "c", "#000000", "2", 1))
        assert [c.name for c in uow.classes.get_all("p1")] == ["a", "c"]


def test_annotations_compare_and_set(uow):
    with uow:
        uow.images.add(Image("i1", "p1", "a.png", 1, 1, "todo", 0, 0))
        shapes = [{"id": "s", "class_id": "c9", "type": "point", "x": 0, "y": 0}]
        saved = Annotations("i1", 0, shapes)
        uow.annotations.add(saved)
        assert saved.version == 1
        with pytest.raises(VersionConflict):
            uow.annotations.add(Annotations("i1", 0, []))
        with pytest.raises(VersionConflict):
            uow.annotations.update(Annotations("i1", 5, []))
        assert uow.annotations.get("i1").shapes == shapes
        assert uow.annotations.uses_class("c9")
        assert not uow.annotations.uses_class("c1")


def test_images_page_and_counts(uow):
    with uow:
        for i in range(3):
            uow.images.add(Image(f"i{i}", "p1", f"{i}.png", 1, 1, "todo", 0, 0))
        page = uow.images.page("p1", None, None, 2)
        assert [i.id for i in page.items] == ["i0", "i1"] and page.next == "i1"
        image = uow.images.get("i2")
        image.status = "done"
        uow.images.update(image)
        assert uow.images.count_by_status("p1")["done"] == 1
