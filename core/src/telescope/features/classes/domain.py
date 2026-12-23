"""Label classes: entities, constants and the repository contract."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from telescope.shared.errors import InvalidInput

PALETTE = (
    "#e86a92",
    "#4f9dde",
    "#f2a93b",
    "#3fb68b",
    "#9b6ad6",
    "#e5533d",
    "#2bb3c0",
    "#c4b43a",
    "#d35fb7",
    "#7a8a99",
)
KEYS = tuple(str(d) for d in range(1, 10))


@dataclass
class LabelClass:
    """A label class of a project, in the order of the side panel."""

    id: str
    project_id: str
    name: str
    color: str
    key: str | None
    position: int

    EDITABLE = ("name", "color", "key")

    def change(self, changes: Mapping[str, str | None]) -> None:
        """Set name, color or key; no other field changes this way."""
        if set(changes) - set(self.EDITABLE):
            raise InvalidInput(f"Only {', '.join(self.EDITABLE)} can change.")
        for name, value in changes.items():
            setattr(self, name, value)


@dataclass
class ClassView(LabelClass):
    """A class with how many saved shapes use it."""

    shapes: int = 0


class ClassRepository(Protocol):
    def get(self, id: str) -> LabelClass:
        """The class, or `NotFound`."""

    def get_all(self, project_id: str) -> list[LabelClass]:
        """The classes of a project in panel order."""

    def add(self, label_class: LabelClass) -> None:
        """Store a new class, or `NameTaken` / `KeyTaken`."""

    def update(self, label_class: LabelClass) -> None:
        """Store every field, or `NotFound` / `NameTaken` / `KeyTaken`."""

    def delete(self, id: str) -> None:
        """Delete the class, or `NotFound`."""
