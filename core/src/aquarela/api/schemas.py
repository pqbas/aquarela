"""The wire contract: request and response models of every route."""

import re
from typing import Annotated, ClassVar, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    Strict,
    StrictFloat,
    StrictInt,
    model_validator,
)

from aquarela.domain.model import Status

COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
KEY = re.compile(r"^[1-9]$")
MAX_LIMIT = 1000
DEFAULT_LIMIT = 100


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


def _digits(v: object) -> object:
    if isinstance(v, str) and not v.isdigit():
        raise ValueError("must be a whole number")
    return int(v) if isinstance(v, str) else v


NonBlank = Annotated[str, Field(min_length=1), AfterValidator(_not_blank)]
Color = Annotated[
    str, _matches(COLOR, "must look like #e86a92"), AfterValidator(str.lower)
]
Key = Annotated[str, _matches(KEY, "must be a digit from 1 to 9")]
Limit = Annotated[int, BeforeValidator(_digits), Field(ge=1, le=MAX_LIMIT)]
Num = StrictInt | StrictFloat
Size = Annotated[StrictInt, Field(gt=0)] | Annotated[StrictFloat, Field(gt=0)]


class Name(BaseModel):
    """The body of `POST` and `PATCH` of a project: a name only, never a folder."""

    model_config = ConfigDict(extra="forbid")
    name: NonBlank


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


AnyShape = Annotated[Box | Polygon | Point, Field(discriminator="type")]


class AnnotationsIn(BaseModel):
    version: Annotated[int, Strict()]
    shapes: list[AnyShape]

    def shape_dicts(self) -> list[dict]:
        return [shape.model_dump() for shape in self.shapes]


class StatusIn(BaseModel):
    status: Status


class PageQuery(BaseModel):
    """The image list's parameters, each given at most once."""

    status: list[Status] = Field(default=[], max_length=1)
    cursor: list[str] = Field(default=[], max_length=1)
    limit: list[Limit] = Field(default=[DEFAULT_LIMIT], max_length=1)
    include: list[Literal["shapes"]] = Field(default=[], max_length=1)

    @property
    def page(self) -> tuple[str | None, str | None, int]:
        return (
            next(iter(self.status), None),
            next(iter(self.cursor), None),
            self.limit[0],
        )
