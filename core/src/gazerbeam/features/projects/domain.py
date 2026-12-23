"""Projects: entities and the contracts of their storage."""

from dataclasses import dataclass
from typing import Literal, NamedTuple, Protocol

ProjectType = Literal["detection", "segmentation", "classification"]


@dataclass
class Project:
    """A set of images to label, kept in the folder at `path`.

    `owns_folder` is true when Gazerbeam created the folder for the project.
    `type` is set on creation and never changes.
    """

    id: str
    name: str
    path: str
    created_at: int
    updated_at: int
    owns_folder: bool = False
    type: ProjectType = "detection"


class ProjectSummary(NamedTuple):
    """A project with its image counts and the fields of its card."""

    project: Project
    image_counts: dict[str, int]
    edited_at: int
    cover_image_id: str | None
    first_unlabeled_image_id: str | None


class ProjectRepository(Protocol):
    def get(self, id: str) -> Project:
        """The project, or `NotFound`."""

    def get_all(self) -> list[Project]: ...

    def add(self, project: Project) -> None: ...

    def update(self, project: Project) -> None:
        """Store the name and `updated_at`, or `NotFound`."""

    def delete(self, id: str) -> None:
        """Delete the project with its classes and images, or `NotFound`."""


class ProjectFolders(Protocol):
    def create(self, name: str) -> str:
        """Create a new, empty folder for the project, or `StorageError`."""

    def remove_empty(self, path: str) -> None: ...

    def trash(self, path: str) -> None:
        """Send the folder to the trash, or `StorageError`."""
