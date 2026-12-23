from typing import Annotated, cast

from pydantic import BaseModel, Strict

from telescope.features.annotations.domain import Shape
from telescope.shared.schemas import AnyShape, Out, StoredShape


class AnnotationsIn(BaseModel):
    version: Annotated[int, Strict()]
    shapes: list[AnyShape]

    def shape_dicts(self) -> list[Shape]:
        return [cast(Shape, shape.model_dump()) for shape in self.shapes]


class AnnotationsOut(Out):
    version: int
    shapes: list[StoredShape]


class VersionOut(Out):
    version: int
