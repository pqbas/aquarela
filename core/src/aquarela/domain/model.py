"""Domain entities: plain dataclasses with no framework or storage details."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, NamedTuple, TypedDict, get_args

from aquarela.domain.errors import InvalidInput

Status = Literal["todo", "in_progress", "in_review", "done"]
STATUSES: tuple[str, ...] = get_args(Status)
UNLABELED: tuple[str, ...] = ("todo", "in_progress")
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


class Point(TypedDict):
    id: str
    class_id: str
    type: Literal["point"]
    x: float
    y: float


Shape = Box | Polygon | Point


@dataclass
class Project:
    """A set of images to label, kept in the folder at `path`.

    `owns_folder` is true when Aquarela created the folder for the project.
    """

    id: str
    name: str
    path: str
    created_at: int
    updated_at: int
    owns_folder: bool = False


@dataclass
class LabelClass:
    """A label class of a project, in the order of the side panel."""

    id: str
    project_id: str
    name: str
    color: str
    key: str | None
    position: int

    EDITABLE = ("name", "color", "key")

    def change(self, changes: Mapping[str, str | None]) -> None:
        """Set name, color or key; no other field changes this way."""
        if set(changes) - set(self.EDITABLE):
            raise InvalidInput(f"Only {', '.join(self.EDITABLE)} can change.")
        for name, value in changes.items():
            setattr(self, name, value)


@dataclass
class ClassView(LabelClass):
    """A class with how many saved shapes use it."""

    shapes: int = 0


@dataclass
class Image:
    """An image file at the root of its project folder."""

    id: str
    project_id: str
    name: str
    width: int
    height: int
    status: str
    created_at: int
    updated_at: int

    def set_status(self, status: str, at: int) -> None:
        if status not in STATUSES:
            raise InvalidInput(f"status: must be one of {', '.join(STATUSES)}")
        self.status = status
        self.updated_at = at


@dataclass
class ImageWithShapes(Image):
    """An image with its saved shapes, for the grid."""

    shapes: list[Shape] = field(default_factory=list)


@dataclass
class ImageStats:
    """What a project's images add up to, for its summary."""

    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(STATUSES, 0))
    last_edited_at: int | None = None
    cover_image_id: str | None = None
    first_unlabeled_image_id: str | None = None


class ProjectSummary(NamedTuple):
    """A project with its image counts and the fields of its card."""

    project: Project
    image_counts: dict[str, int]
    edited_at: int
    cover_image_id: str | None
    first_unlabeled_image_id: str | None


@dataclass
class ImagePage:
    """One page of images and the cursor of the next one, if any."""

    items: list[Image]
    next: str | None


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
    if shape["type"] == "polygon":
        return [(x, y) for x, y in shape["points"]]
    return [(shape["x"], shape["y"])]
