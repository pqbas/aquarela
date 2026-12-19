from fastapi import APIRouter, Response

from aquarela.api.deps import Uow
from aquarela.api.schemas import Name
from aquarela.domain.model import Project, ProjectSummary
from aquarela.services import projects

router = APIRouter(prefix="/api/projects")


def project_out(p: Project) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "path": p.path,
        "created_at": p.created_at,
        "updated_at": p.updated_at,
    }


def summary_out(s: ProjectSummary) -> dict:
    return {
        **project_out(s.project),
        "image_counts": s.image_counts,
        "edited_at": s.edited_at,
        "cover_image_id": s.cover_image_id,
        "first_unlabeled_image_id": s.first_unlabeled_image_id,
    }


@router.get("")
def list_projects(uow: Uow) -> list[dict]:
    return [summary_out(s) for s in projects.list_projects(uow)]


@router.post("", status_code=201)
def create_project(data: Name, uow: Uow) -> dict:
    return project_out(projects.create_project(uow, data.name))


@router.get("/{pid}")
def project_detail(pid: str, uow: Uow) -> dict:
    return summary_out(projects.project_detail(uow, pid))


@router.patch("/{pid}")
def rename_project(pid: str, data: Name, uow: Uow) -> dict:
    return project_out(projects.rename_project(uow, pid, data.name))


@router.delete("/{pid}", status_code=204)
def delete_project(pid: str, uow: Uow) -> Response:
    projects.delete_project(uow, pid)
    return Response(status_code=204)
