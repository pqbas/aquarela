from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, Strict, StrictFloat, StrictInt

from aquarela.api.deps import ImageExists, Uow
from aquarela.services import annotations

router = APIRouter(prefix="/api/images/{iid}/annotations")

Num = StrictInt | StrictFloat
Size = Annotated[StrictInt, Field(gt=0)] | Annotated[StrictFloat, Field(gt=0)]


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Annotated[str, Strict(), Field(min_length=1)]
    class_id: Annotated[str, Strict()]


class Box(Shape):
    type: Literal["box"]
    x: Num
    y: Num
    w: Size
    h: Size


class Polygon(Shape):
    type: Literal["polygon"]
    points: list[tuple[Num, Num]] = Field(min_length=3)


class Point(Shape):
    type: Literal["point"]
    x: Num
    y: Num


class AnnotationsIn(BaseModel):
    version: Annotated[int, Strict()]
    shapes: list[Annotated[Box | Polygon | Point, Field(discriminator="type")]]

    def shape_dicts(self) -> list[dict]:
        return [shape.model_dump() for shape in self.shapes]


@router.get("")
def get_annotations(iid: str, uow: Uow) -> dict:
    saved = annotations.get_annotations(uow, iid)
    return {"version": saved.version, "shapes": saved.shapes}


@router.put("", dependencies=[ImageExists])
def put_annotations(iid: str, data: AnnotationsIn, uow: Uow) -> dict:
    saved = annotations.save_annotations(uow, iid, data.version, data.shape_dicts())
    return {"version": saved.version}
