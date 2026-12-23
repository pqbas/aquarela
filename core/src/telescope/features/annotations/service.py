"""Use cases of the shapes of an image."""

from telescope.features.annotations.domain import (
    ACCEPTED_SHAPES,
    Annotations,
    Shape,
    ShapeType,
    corners,
)
from telescope.features.images.domain import Image
from telescope.shared.errors import InvalidInput
from telescope.shared.uow import UnitOfWork


def get_annotations(uow: UnitOfWork, iid: str) -> Annotations:
    with uow:
        uow.images.get(iid)
        return uow.annotations.get(iid)


def save_annotations(
    uow: UnitOfWork, iid: str, version: int, shapes: list[Shape]
) -> Annotations:
    """Save `shapes` over `version`, the version the client read."""
    with uow:
        image = uow.images.get(iid)
        accepted = ACCEPTED_SHAPES[uow.projects.get(image.project_id).type]
        class_ids = {c.id for c in uow.classes.get_all(image.project_id)}
        check_shapes(shapes, accepted, class_ids, image)
        annotations = Annotations(iid, version, shapes)
        if version == 0:
            uow.annotations.add(annotations)
        else:
            uow.annotations.update(annotations)
        uow.commit()
        return annotations


def check_shapes(
    shapes: list[Shape],
    accepted: frozenset[ShapeType],
    class_ids: set[str],
    image: Image,
) -> None:
    """The project accepts each type, ids are unique, classes belong to the
    project and shapes fit the image."""
    ids = [s["id"] for s in shapes]
    if len(set(ids)) != len(ids):
        raise InvalidInput("shapes: ids must be unique")
    for s in shapes:
        if s["type"] not in accepted:
            raise InvalidInput(f"shapes: this project does not accept {s['type']}")
        if s["class_id"] not in class_ids:
            raise InvalidInput(f"shapes: unknown class_id {s['class_id']}")
        if any(
            not (0 <= x <= image.width and 0 <= y <= image.height)
            for x, y in corners(s)
        ):
            raise InvalidInput(f"shapes: shape {s['id']} is outside the image")
