"""Field types and models shared by the request and response models of features."""

import re
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    Strict,
    StrictFloat,
    StrictInt,
)

COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
KEY = re.compile(r"^[1-9]$")


def _not_blank(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("must not be blank")
    return v


def _matches(pattern: re.Pattern, what: str) -> AfterValidator:
    def check(v: str | None) -> str | None:
        if v is not None and not pattern.match(v):
            raise ValueError(what)
        return v

    return AfterValidator(check)


NonBlank = Annotated[str, Field(min_length=1), AfterValidator(_not_blank)]
Color = Annotated[
    str, _matches(COLOR, "must look like #e86a92"), AfterValidator(str.lower)
]
Key = Annotated[str, _matches(KEY, "must be a digit from 1 to 9")]
Num = StrictInt | StrictFloat
Size = Annotated[StrictInt, Field(gt=0)] | Annotated[StrictFloat, Field(gt=0)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ShapeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Annotated[str, Strict(), Field(min_length=1)]
    class_id: Annotated[str, Strict()]


class Box(ShapeIn):
    type: Literal["box"]
    x: Num
    y: Num
    w: Size
    h: Size


def _no_consecutive_repeats(
    points: list[tuple[Num, Num]],
) -> list[tuple[Num, Num]]:
    if any(points[i - 1] == points[i] for i in range(len(points))):
        raise ValueError("consecutive points must differ")
    return points


class Polygon(ShapeIn):
    type: Literal["polygon"]
    points: Annotated[
        list[tuple[Num, Num]],
        Field(min_length=3, max_length=1000),
        AfterValidator(_no_consecutive_repeats),
    ]


AnyShape = Annotated[Box | Polygon, Field(discriminator="type")]
StoredShape = Annotated[AnyShape | dict[str, Any], Field(union_mode="left_to_right")]
