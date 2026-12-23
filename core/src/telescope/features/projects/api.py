from fastapi import APIRouter, Response

from telescope.deps import ProjectExists, Uow
from telescope.features.projects import service as projects
from telescope.features.projects.domain import Project, ProjectSummary
from telescope.features.projects.schemas import (
    ProjectIn,
    ProjectOut,
    ProjectPatch,
    ProjectSummaryOut,
)

router = APIRouter(prefix="/api/projects")


@router.get("", response_model=list[ProjectSummaryOut])
def list_projects(uow: Uow) -> list[ProjectSummary]:
    return projects.list_projects(uow)


@router.post("", status_code=201, response_model=ProjectOut)
def create_project(data: ProjectIn, uow: Uow) -> Project:
    return projects.create_project(uow, data.name, data.type)


@router.get("/{pid}", response_model=ProjectSummaryOut)
def project_detail(pid: str, uow: Uow) -> ProjectSummary:
    return projects.project_detail(uow, pid)


@router.patch("/{pid}", response_model=ProjectOut, dependencies=[ProjectExists])
def rename_project(pid: str, data: ProjectPatch, uow: Uow) -> Project:
    return projects.rename_project(uow, pid, data.name)


@router.delete("/{pid}", status_code=204)
def delete_project(pid: str, uow: Uow) -> Response:
    projects.delete_project(uow, pid)
    return Response(status_code=204)
