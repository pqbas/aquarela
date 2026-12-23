"""In-memory adapters with the same contracts as the SQL ones."""

from collections import Counter
from copy import deepcopy

from telescope.features.annotations.domain import Annotations
from telescope.features.images.domain import (
    STATUSES,
    UNLABELED,
    ImagePage,
    ImageStats,
)
from telescope.features.images.storage import LocalImageFiles
from telescope.features.images.thumbnails import LocalThumbnails
from telescope.features.projects.storage import LocalProjectFolders
from telescope.shared.errors import (
    Conflict,
    KeyTaken,
    NameTaken,
    NotFound,
    VersionConflict,
)


class FakeRepository:
    """Stores copies, so changes need `update` to be seen, as with a database."""

    missing = "Not found."

    def __init__(self) -> None:
        self.items: dict = {}

    def get(self, id):
        if id not in self.items:
            raise NotFound(self.missing)
        return deepcopy(self.items[id])

    def add(self, item) -> None:
        self.items[item.id] = deepcopy(item)

    def update(self, item) -> None:
        self.get(item.id)
        self.items[item.id] = deepcopy(item)

    def delete(self, id) -> None:
        self.get(id)
        del self.items[id]


class FakeProjects(FakeRepository):
    def get_all(self):
        return [deepcopy(p) for _, p in sorted(self.items.items())]


class FakeClasses(FakeRepository):
    def get_all(self, project_id):
        found = [c for c in self.items.values() if c.project_id == project_id]
        return deepcopy(sorted(found, key=lambda c: (c.position, c.id)))

    def add(self, item) -> None:
        self._check_unique(item)
        super().add(item)

    def update(self, item) -> None:
        self._check_unique(item)
        super().update(item)

    def _check_unique(self, item) -> None:
        others = [c for c in self.get_all(item.project_id) if c.id != item.id]
        if any(c.name == item.name for c in others):
            raise NameTaken("Another class already has that name.")
        if item.key is not None and any(c.key == item.key for c in others):
            raise KeyTaken("Another class already uses that key.")


class FakeImages(FakeRepository):
    def add(self, item) -> None:
        if any(
            i.project_id == item.project_id and i.name == item.name
            for i in self.items.values()
        ):
            raise Conflict(item.name)
        super().add(item)

    def names(self, project_id):
        return [i.name for i in self.items.values() if i.project_id == project_id]

    def page(self, project_id, status, cursor, limit):
        found = sorted(
            (i for i in self.items.values() if i.project_id == project_id),
            key=lambda i: i.id,
        )
        found = [
            i
            for i in found
            if (not status or i.status == status) and i.id > (cursor or "")
        ]
        items = deepcopy(found[:limit])
        return ImagePage(items, items[-1].id if len(found) > limit else None)

    def count_by_status(self, project_id):
        counts = dict.fromkeys(STATUSES, 0)
        for image in self.items.values():
            if image.project_id == project_id:
                counts[image.status] += 1
        return counts

    def stats(self, project_id):
        mine = sorted(
            (i for i in self.items.values() if i.project_id == project_id),
            key=lambda i: i.id,
        )
        unlabeled = [i.id for i in mine if i.status in UNLABELED]
        return ImageStats(
            counts=self.count_by_status(project_id),
            last_edited_at=max((i.updated_at for i in mine), default=None),
            cover_image_id=mine[0].id if mine else None,
            first_unlabeled_image_id=unlabeled[0] if unlabeled else None,
        )

    def stats_per_project(self):
        ids = {i.project_id for i in self.items.values()}
        return {pid: self.stats(pid) for pid in ids}


class FakeAnnotations:
    def __init__(self) -> None:
        self.items: dict[str, Annotations] = {}

    def get(self, image_id):
        return deepcopy(self.items.get(image_id, Annotations(image_id)))

    def add(self, annotations) -> None:
        self._save(annotations)

    def update(self, annotations) -> None:
        self._save(annotations)

    def uses_class(self, class_id):
        return any(
            s.get("class_id") == class_id for a in self.items.values() for s in a.shapes
        )

    def with_class(self, class_id):
        return [
            deepcopy(a)
            for a in self.items.values()
            if any(s.get("class_id") == class_id for s in a.shapes)
        ]

    def shape_counts(self, project_id):
        return dict(
            Counter(s.get("class_id") for a in self.items.values() for s in a.shapes)
        )

    def _save(self, annotations) -> None:
        if self.get(annotations.image_id).version != annotations.version:
            raise VersionConflict("The annotations changed since you loaded them.")
        annotations.version += 1
        self.items[annotations.image_id] = deepcopy(annotations)


class FakeUnitOfWork:
    def __init__(self) -> None:
        self.projects = FakeProjects()
        self.classes = FakeClasses()
        self.images = FakeImages()
        self.annotations = FakeAnnotations()
        self.folders = LocalProjectFolders()
        self.files = LocalImageFiles()
        self.thumbnails = LocalThumbnails()
        self.commits = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        pass

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        pass
