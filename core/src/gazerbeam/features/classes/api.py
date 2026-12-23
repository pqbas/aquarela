from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from gazerbeam.deps import ProjectExists, Uow
from gazerbeam.features.classes import service as classes
from gazerbeam.features.classes.domain import ClassView
from gazerbeam.features.classes.schemas import ClassIn, ClassOut, ClassPatch

router = APIRouter(prefix="/api/projects/{pid}/classes", dependencies=[ProjectExists])


@router.get("", response_model=list[ClassOut])
def list_classes(pid: str, uow: Uow) -> list[ClassView]:
    return classes.list_classes(uow, pid)


@router.post("", status_code=201, response_model=ClassOut)
def create_class(pid: str, data: ClassIn, uow: Uow) -> ClassView:
    return classes.create_class(uow, pid, data.name, **data.picked())


@router.patch("/{cid}", response_model=ClassOut)
def update_class(pid: str, cid: str, data: ClassPatch, uow: Uow) -> ClassView:
    return classes.update_class(uow, pid, cid, data.changes(), data.position)


@router.delete("/{cid}", status_code=204)
def delete_class(
    pid: str,
    cid: str,
    uow: Uow,
    with_labels: Annotated[Literal["true", "false"], Query()] = "false",
) -> Response:
    classes.delete_class(uow, pid, cid, with_labels == "true")
    return Response(status_code=204)
