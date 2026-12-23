from typing import Annotated

from fastapi import Depends, Request

from gazerbeam.db.uow import SqlUnitOfWork
from gazerbeam.features.images import service as images
from gazerbeam.features.projects import service as projects
from gazerbeam.shared.uow import UnitOfWork


def get_uow(request: Request) -> UnitOfWork:
    """The composition root: the only place that picks the SQL adapters."""
    return SqlUnitOfWork(request.app.state.engine)


Uow = Annotated[UnitOfWork, Depends(get_uow)]


def _project_exists(pid: str, uow: Uow) -> None:
    projects.get_project(uow, pid)


def _image_exists(iid: str, uow: Uow) -> None:
    images.get_image(uow, iid)


ProjectExists = Depends(_project_exists)
"""Answer 404 for a missing project before the query or body is checked."""

ImageExists = Depends(_image_exists)
"""Answer 404 for a missing image before the query or body is checked."""
