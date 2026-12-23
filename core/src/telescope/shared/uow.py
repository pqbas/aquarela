"""The unit of work the services depend on. Adapters implement it."""

from typing import Protocol

from typing_extensions import Self

from telescope.features.annotations.domain import AnnotationRepository
from telescope.features.classes.domain import ClassRepository
from telescope.features.images.domain import ImageFiles, ImageRepository, Thumbnails
from telescope.features.projects.domain import ProjectFolders, ProjectRepository


class UnitOfWork(Protocol):
    """One transaction over every repository, plus the files on disk.

    Exiting without commit discards the transaction; files are not transactional.
    """

    projects: ProjectRepository
    classes: ClassRepository
    images: ImageRepository
    annotations: AnnotationRepository
    folders: ProjectFolders
    files: ImageFiles
    thumbnails: Thumbnails

    def __enter__(self) -> Self: ...

    def __exit__(self, *exc: object) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...
