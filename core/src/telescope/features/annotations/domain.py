"""Shapes of an image: entities, invariants and the repository contract."""

from dataclasses import dataclass, field
from typing import Literal, Protocol, TypedDict

from telescope.features.projects.domain import ProjectType


class Box(TypedDict):
    id: str
    class_id: str
    type: Literal["box"]
    x: float
    y: float
    w: float
    h: float


class Polygon(TypedDict):
    id: str
    class_id: str
    type: Literal["polygon"]
    points: list[tuple[float, float]]


Shape = Box | Polygon
ShapeType = Literal["box", "polygon"]

ACCEPTED_SHAPES: dict[ProjectType, frozenset[ShapeType]] = {
    "detection": frozenset({"box"}),
    "segmentation": frozenset({"polygon"}),
    "classification": frozenset(),
}


@dataclass
class Annotations:
    """The shapes of one image. Version 0 means nothing was saved yet."""

    image_id: str
    version: int = 0
    shapes: list[Shape] = field(default_factory=list)


def corners(shape: Shape) -> list[tuple[float, float]]:
    """The points of a shape that must lie inside its image."""
    if shape["type"] == "box":
        x, y = shape["x"], shape["y"]
        return [(x, y), (x + shape["w"], y + shape["h"])]
    return [(x, y) for x, y in shape["points"]]


class AnnotationRepository(Protocol):
    def get(self, image_id: str) -> Annotations:
        """The saved shapes, or version 0 with no shapes."""

    def add(self, annotations: Annotations) -> None:
        """Save the first version, or `VersionConflict` if one exists."""

    def update(self, annotations: Annotations) -> None:
        """Save over `annotations.version`, or `VersionConflict` if it changed."""

    def uses_class(self, class_id: str) -> bool:
        """Whether any saved shape has this class."""

    def with_class(self, class_id: str) -> list[Annotations]:
        """The saved annotations of every image with a shape of this class."""

    def shape_counts(self, project_id: str) -> dict[str, int]:
        """How many saved shapes of the project's images use each class id."""

    def shapes_of(self, image_ids: list[str]) -> dict[str, list[Shape]]:
        """The saved shapes of each image that has some, in one query."""
