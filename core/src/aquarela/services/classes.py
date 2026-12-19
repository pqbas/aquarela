"""Use cases of label classes."""

from collections.abc import Mapping
from enum import Enum
from typing import Literal

from aquarela.domain.errors import ClassInUse, InvalidInput, NameTaken, NotFound
from aquarela.domain.model import ClassView, LabelClass
from aquarela.domain.ports import UnitOfWork
from aquarela.ids import new_id

FIELDS = ("name", "color", "key")
PALETTE = (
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
)
KEYS = tuple(str(d) for d in range(1, 10))


class Pick(Enum):
    """Let the server choose a free value."""

    FREE = "free"


FREE = Pick.FREE


def list_classes(uow: UnitOfWork, pid: str) -> list[ClassView]:
    """The classes of the project in panel order, with how many shapes use each."""
    with uow:
        uow.projects.get(pid)
        counts = uow.annotations.shape_counts(pid)
        return [_view(c, counts) for c in uow.classes.get_all(pid)]


def create_class(
    uow: UnitOfWork,
    pid: str,
    name: str,
    color: str | Literal[Pick.FREE] = FREE,
    key: str | None | Literal[Pick.FREE] = FREE,
) -> ClassView:
    """Add a class at the end of the panel, picking a free color or key if asked."""
    with uow:
        uow.projects.get(pid)
        others = uow.classes.get_all(pid)
        _check_name(others, None, name)
        if color is FREE:
            color = _free_color(others)
        if key is FREE:
            key = _free_key(others)
        label_class = LabelClass(new_id(), pid, name, color, key, len(others))
        uow.classes.add(label_class)
        uow.commit()
        return _view(label_class, {})


def update_class(
    uow: UnitOfWork,
    pid: str,
    cid: str,
    changes: Mapping[str, str | None],
    position: int | None = None,
) -> ClassView:
    """Apply `changes` to name, color or key and optionally move to `position`."""
    if set(changes) - set(FIELDS):
        raise InvalidInput(f"Only {', '.join(FIELDS)} can change.")
    with uow:
        label_class = _get(uow, pid, cid)
        ordered = uow.classes.get_all(pid)
        name = changes.get("name")
        if name is not None:
            _check_name(ordered, cid, name)
        for field, value in changes.items():
            setattr(label_class, field, value)
        moved = []
        if position is not None:
            moved = _move(ordered, label_class, position)
        uow.classes.update(label_class)
        for other in moved:
            uow.classes.update(other)
        counts = uow.annotations.shape_counts(pid)
        uow.commit()
        return _view(label_class, counts)


def delete_class(
    uow: UnitOfWork, pid: str, cid: str, with_labels: bool = False
) -> None:
    """Delete a class; its shapes go with it only when `with_labels` is set."""
    with uow:
        _get(uow, pid, cid)
        affected = uow.annotations.with_class(cid)
        if affected and not with_labels:
            shapes = sum(_uses(a.shapes, cid) for a in affected)
            raise ClassInUse("Some labels use this class.", shapes, len(affected))
        for annotations in affected:
            annotations.shapes = [s for s in annotations.shapes if s["class_id"] != cid]
            uow.annotations.update(annotations)
        uow.classes.delete(cid)
        for index, other in enumerate(uow.classes.get_all(pid)):
            if other.position != index:
                other.position = index
                uow.classes.update(other)
        uow.commit()


def _view(label_class: LabelClass, counts: dict[str, int]) -> ClassView:
    return ClassView(**vars(label_class), shapes=counts.get(label_class.id, 0))


def _uses(shapes: list[dict], cid: str) -> int:
    return sum(1 for s in shapes if s["class_id"] == cid)


def _check_name(classes: list[LabelClass], cid: str | None, name: str) -> None:
    """Names are unique in the project ignoring letter case."""
    folded = name.casefold()
    if any(c.id != cid and c.name.casefold() == folded for c in classes):
        raise NameTaken("Another class already has that name.")


def _free_color(classes: list[LabelClass]) -> str:
    used = {c.color.lower() for c in classes}
    free = (c for c in PALETTE if c not in used)
    return next(free, PALETTE[len(classes) % len(PALETTE)])


def _free_key(classes: list[LabelClass]) -> str | None:
    used = {c.key for c in classes}
    return next((k for k in KEYS if k not in used), None)


def _get(uow: UnitOfWork, pid: str, cid: str) -> LabelClass:
    uow.projects.get(pid)
    label_class = uow.classes.get(cid)
    if label_class.project_id != pid:
        raise NotFound("Class not found.")
    return label_class


def _move(
    ordered: list[LabelClass], label_class: LabelClass, position: int
) -> list[LabelClass]:
    """Renumber the panel with `label_class` at `position`; return the others moved."""
    others = [c for c in ordered if c.id != label_class.id]
    others.insert(min(position, len(others)), label_class)
    moved = []
    for index, item in enumerate(others):
        if item.position != index and item is not label_class:
            moved.append(item)
        item.position = index
    return moved
