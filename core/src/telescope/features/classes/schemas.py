from typing import Annotated, ClassVar

from pydantic import BaseModel, Field, StrictInt, model_validator

from telescope.features.classes.domain import LabelClass
from telescope.shared.schemas import Color, Key, NonBlank, Out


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
