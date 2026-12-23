from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field, model_validator

from gazerbeam.features.images.domain import Status
from gazerbeam.shared.schemas import Out, StoredShape

MAX_LIMIT = 1000
DEFAULT_LIMIT = 100


def _digits(v: object) -> object:
    if isinstance(v, str) and not v.isdigit():
        raise ValueError("must be a whole number")
    return int(v) if isinstance(v, str) else v


Limit = Annotated[int, BeforeValidator(_digits), Field(ge=1, le=MAX_LIMIT)]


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

    shapes: list[StoredShape] = Field(default_factory=list)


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
