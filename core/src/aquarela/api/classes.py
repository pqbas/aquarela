from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from aquarela.api.deps import ProjectExists, Uow
from aquarela.api.schemas import ClassIn, ClassPatch
from aquarela.domain.model import ClassView
from aquarela.services import classes

router = APIRouter(prefix="/api/projects/{pid}/classes")


def class_out(c: ClassView) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "color": c.color,
        "key": c.key,
        "position": c.position,
        "shapes": c.shapes,
    }


ProjectChecked = [ProjectExists]


@router.get("", dependencies=ProjectChecked)
def list_classes(pid: str, uow: Uow) -> list[dict]:
    return [class_out(c) for c in classes.list_classes(uow, pid)]


@router.post("", status_code=201, dependencies=ProjectChecked)
def create_class(pid: str, data: ClassIn, uow: Uow) -> dict:
    return class_out(classes.create_class(uow, pid, data.name, **data.picked()))


@router.patch("/{cid}", dependencies=ProjectChecked)
def update_class(pid: str, cid: str, data: ClassPatch, uow: Uow) -> dict:
    return class_out(classes.update_class(uow, pid, cid, data.changes(), data.position))


@router.delete("/{cid}", status_code=204, dependencies=ProjectChecked)
def delete_class(
    pid: str,
    cid: str,
    uow: Uow,
    with_labels: Annotated[Literal["true", "false"], Query()] = "false",
) -> Response:
    classes.delete_class(uow, pid, cid, with_labels == "true")
    return Response(status_code=204)
