from typing import Annotated, ClassVar, Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field, StrictInt, model_validator

from aquarela.api.deps import ProjectExists, Uow
from aquarela.api.schemas import Color, Key, NonBlank
from aquarela.domain.model import LabelClass
from aquarela.services import classes

router = APIRouter(prefix="/api/projects/{pid}/classes")


class NotNull(BaseModel):
    """A field listed in `not_null` may be left out but never sent as null."""

    not_null: ClassVar[tuple[str, ...]] = ()

    @model_validator(mode="after")
    def _no_nulls(self) -> "NotNull":
        nulls = [f for f in self.not_null if f in self.model_fields_set]
        nulls = [f for f in nulls if getattr(self, f) is None]
        if nulls:
            raise ValueError(f"{', '.join(nulls)} cannot be null")
        return self


class ClassIn(NotNull):
    not_null: ClassVar[tuple[str, ...]] = ("color",)
    name: NonBlank
    color: Color | None = None
    key: Key | None = None

    def picked(self) -> dict:
        """Color and key to store; the ones left out are picked by the server."""
        sent = self.model_fields_set
        return {f: getattr(self, f) for f in ("color", "key") if f in sent}


class ClassPatch(NotNull):
    not_null: ClassVar[tuple[str, ...]] = ("name", "color", "position")
    name: NonBlank | None = None
    color: Color | None = None
    key: Key | None = None
    position: Annotated[StrictInt, Field(ge=0)] | None = None

    def changes(self) -> dict[str, str | None]:
        sent = self.model_fields_set
        return {f: getattr(self, f) for f in ("name", "color", "key") if f in sent}


def class_out(c: LabelClass, shapes: int) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "color": c.color,
        "key": c.key,
        "position": c.position,
        "shapes": shapes,
    }


ProjectChecked = [ProjectExists]


@router.get("", dependencies=ProjectChecked)
def list_classes(pid: str, uow: Uow) -> list[dict]:
    counts = classes.shape_counts(uow, pid)
    return [class_out(c, counts.get(c.id, 0)) for c in classes.list_classes(uow, pid)]


@router.post("", status_code=201, dependencies=ProjectChecked)
def create_class(pid: str, data: ClassIn, uow: Uow) -> dict:
    return class_out(classes.create_class(uow, pid, data.name, **data.picked()), 0)


@router.patch("/{cid}", dependencies=ProjectChecked)
def update_class(pid: str, cid: str, data: ClassPatch, uow: Uow) -> dict:
    changed = classes.update_class(uow, pid, cid, data.changes(), data.position)
    return class_out(changed, classes.shape_counts(uow, pid).get(changed.id, 0))


@router.delete("/{cid}", status_code=204, dependencies=ProjectChecked)
def delete_class(
    pid: str,
    cid: str,
    uow: Uow,
    with_labels: Annotated[Literal["true", "false"], Query()] = "false",
) -> Response:
    classes.delete_class(uow, pid, cid, with_labels == "true")
    return Response(status_code=204)
