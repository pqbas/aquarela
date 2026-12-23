"""Images: entities, constants and the contracts of their storage."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Literal, Protocol, get_args

from telescope.features.annotations.domain import Shape
from telescope.shared.errors import InvalidInput

Status = Literal["todo", "in_progress", "in_review", "done"]
STATUSES: tuple[str, ...] = get_args(Status)
UNLABELED: tuple[str, ...] = ("todo", "in_progress")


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


@dataclass
class ImagePage:
    """One page of images and the cursor of the next one, if any."""

    items: list[Image]
    next: str | None


class ImageRepository(Protocol):
    def get(self, id: str) -> Image:
        """The image, or `NotFound`."""

    def add(self, image: Image) -> None:
        """Store a new image, or `Conflict` if its name is already stored."""

    def update(self, image: Image) -> None:
        """Store the status and `updated_at`, or `NotFound`."""

    def names(self, project_id: str) -> list[str]:
        """The names of every image of the project."""

    def page(
        self, project_id: str, status: str | None, cursor: str | None, limit: int
    ) -> ImagePage:
        """Images after `cursor` in id order, optionally with one status."""

    def count_by_status(self, project_id: str) -> dict[str, int]:
        """How many images of the project have each status."""

    def stats(self, project_id: str) -> ImageStats:
        """Counts, cover, first unlabeled image and last edit of a project."""

    def stats_per_project(self) -> dict[str, ImageStats]:
        """`stats` of every project that has images, by project id, in one query."""


class ImageFiles(Protocol):
    def names(self, folder: str) -> list[str]:
        """Every name in the folder, or `StorageError`."""

    def size(self, file: BinaryIO, name: str) -> tuple[int, int]:
        """Width and height of an image file, or `Unsupported`."""

    def write(self, source: BinaryIO, folder: str, name: str) -> None:
        """Write a new file, or `NameTaken` / `StorageError`."""

    def remove(self, folder: str, name: str) -> None: ...

    def locate(self, folder: str, name: str) -> Path:
        """The file inside the folder, or `NotFound`."""


class Thumbnails(Protocol):
    def get(self, project_id: str, image_id: str) -> bytes | None: ...

    def render(self, path: Path, width: int, height: int) -> bytes:
        """The JPEG thumbnail of an image file, or `Unsupported`."""

    def put(self, project_id: str, image_id: str, data: bytes) -> None: ...

    def remove_project(self, project_id: str) -> None: ...
