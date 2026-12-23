"""Use cases of projects."""

from telescope.features.images.domain import ImageStats
from telescope.features.projects.domain import Project, ProjectSummary, ProjectType
from telescope.shared.errors import NameTaken
from telescope.shared.ids import new_id, now_ms
from telescope.shared.uow import UnitOfWork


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


def create_project(
    uow: UnitOfWork, name: str, type: ProjectType = "detection"
) -> Project:
    """Create a project with its own new, empty folder under the projects root."""
    with uow:
        _check_name_free(uow, name)
    folder = uow.folders.create(name)
    now = now_ms()
    project = Project(new_id(), name, folder, now, now, owns_folder=True, type=type)
    try:
        with uow:
            _check_name_free(uow, name)
            uow.projects.add(project)
            uow.commit()
    except BaseException:
        uow.folders.remove_empty(folder)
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
    """Delete the project, sending its folder to the trash if Telescope made it.

    The folder moves before the commit, so a failed move deletes nothing.
    """
    with uow:
        project = uow.projects.get(pid)
        uow.projects.delete(pid)
        if project.owns_folder:
            uow.folders.trash(project.path)
        uow.commit()
    uow.thumbnails.remove_project(pid)


def _check_name_free(uow: UnitOfWork, name: str, pid: str | None = None) -> None:
    """Project names are unique ignoring letter case; `pid` is the one renamed."""
    wanted = name.casefold()
    if any(p.name.casefold() == wanted and p.id != pid for p in uow.projects.get_all()):
        raise NameTaken("Another project has that name.")
