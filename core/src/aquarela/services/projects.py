"""Use cases of projects."""

from pathlib import Path

from aquarela.domain.errors import NameTaken
from aquarela.domain.model import ImageStats, Project, ProjectSummary
from aquarela.domain.ports import UnitOfWork
from aquarela.ids import new_id, now_ms
from aquarela.storage import thumbnails
from aquarela.storage.folders import create_folder, move_to_trash, remove_empty_folder


def list_projects(uow: UnitOfWork) -> list[ProjectSummary]:
    """Every project, oldest first, with the summary of its images."""
    with uow:
        stats = uow.images.stats_per_project()
        return [
            _summary(p, stats.get(p.id, ImageStats())) for p in uow.projects.get_all()
        ]


def get_project(uow: UnitOfWork, pid: str) -> Project:
    with uow:
        return uow.projects.get(pid)


def project_detail(uow: UnitOfWork, pid: str) -> ProjectSummary:
    """The project with the summary of its images."""
    with uow:
        return _summary(uow.projects.get(pid), uow.images.stats(pid))


def _summary(project: Project, stats: ImageStats) -> ProjectSummary:
    """`edited_at` is the latest change to the project, its images or its labels."""
    return ProjectSummary(
        project=project,
        image_counts=stats.counts,
        edited_at=max(project.updated_at, stats.last_edited_at or 0),
        cover_image_id=stats.cover_image_id,
        first_unlabeled_image_id=stats.first_unlabeled_image_id,
    )


def create_project(uow: UnitOfWork, name: str) -> Project:
    """Create a project with its own new, empty folder under the projects root."""
    with uow:
        _check_name_free(uow, name)
    folder = create_folder(name)
    now = now_ms()
    project = Project(new_id(), name, str(folder), now, now, owns_folder=True)
    try:
        with uow:
            _check_name_free(uow, name)
            uow.projects.add(project)
            uow.commit()
    except BaseException:
        remove_empty_folder(folder)
        raise
    return project


def rename_project(uow: UnitOfWork, pid: str, name: str) -> Project:
    with uow:
        project = uow.projects.get(pid)
        _check_name_free(uow, name, pid)
        project.name = name
        project.updated_at = now_ms()
        uow.projects.update(project)
        uow.commit()
        return project


def delete_project(uow: UnitOfWork, pid: str) -> None:
    """Delete the project, sending its folder to the trash if Aquarela made it.

    The folder moves before the commit, so a failed move deletes nothing.
    """
    with uow:
        project = uow.projects.get(pid)
        uow.projects.delete(pid)
        if project.owns_folder:
            move_to_trash(Path(project.path))
        uow.commit()
    thumbnails.remove_project(pid)


def _check_name_free(uow: UnitOfWork, name: str, pid: str | None = None) -> None:
    """Project names are unique ignoring letter case; `pid` is the one renamed."""
    wanted = name.casefold()
    if any(p.name.casefold() == wanted and p.id != pid for p in uow.projects.get_all()):
        raise NameTaken("Another project has that name.")
