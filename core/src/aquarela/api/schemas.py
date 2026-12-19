"""The wire contract: request and response models of every route."""

import re
from typing import Annotated, Any, ClassVar, Literal, cast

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

from aquarela.domain.model import LabelClass, ProjectSummary, Shape, Status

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


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Name(BaseModel):
    """The body of `POST` and `PATCH` of a project: a name only, never a folder."""

    model_config = ConfigDict(extra="forbid")
    name: NonBlank


class ProjectOut(Out):
    id: str
    name: str
    path: str
    created_at: int
    updated_at: int


class ProjectSummaryOut(ProjectOut):
    image_counts: dict[str, int]
    edited_at: int
    cover_image_id: str | None
    first_unlabeled_image_id: str | None

    @model_validator(mode="before")
    @classmethod
    def _flatten(cls, data: Any) -> Any:
        if isinstance(data, ProjectSummary):
            return {**vars(data.project), **data._asdict()}
        return data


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
        return {f: getattr(self, f) for f in LabelClass.EDITABLE if f in sent}


class ClassOut(Out):
    id: str
    name: str
    color: str
    key: str | None
    position: int
    shapes: int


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


class Polygon(ShapeIn):
    type: Literal["polygon"]
    points: list[tuple[Num, Num]] = Field(min_length=3)


class Point(ShapeIn):
    type: Literal["point"]
    x: Num
    y: Num


AnyShape = Annotated[Box | Polygon | Point, Field(discriminator="type")]


class AnnotationsIn(BaseModel):
    version: Annotated[int, Strict()]
    shapes: list[AnyShape]

    def shape_dicts(self) -> list[Shape]:
        return [cast(Shape, shape.model_dump()) for shape in self.shapes]


class AnnotationsOut(Out):
    version: int
    shapes: list[AnyShape]


class VersionOut(Out):
    version: int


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


class ImageOut(Out):
    id: str
    name: str
    width: int
    height: int
    status: Status


class GridImageOut(ImageOut):
    """An image of the list; `shapes` is only sent with `include=shapes`."""

    shapes: list[AnyShape] = []


class ImagePageOut(Out):
    items: list[GridImageOut]
    next: str | None


class ProblemOut(Out):
    code: str
    message: str


class FailureOut(Out):
    file: str
    error: ProblemOut

    @model_validator(mode="before")
    @classmethod
    def _nest(cls, data: Any) -> Any:
        """A rejected file of the service is flat; the wire nests its error."""
        return {"file": data.file, "error": data} if hasattr(data, "code") else data


class UploadOut(Out):
    added: list[ImageOut]
    failed: list[FailureOut]
