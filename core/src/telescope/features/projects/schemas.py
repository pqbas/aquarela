from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

from telescope.features.projects.domain import ProjectSummary, ProjectType
from telescope.shared.schemas import NonBlank, Out


class ProjectPatch(BaseModel):
    """The body of `PATCH` of a project: a name only, never a folder or a type."""

    model_config = ConfigDict(extra="forbid")
    name: NonBlank


class ProjectIn(ProjectPatch):
    """The body of `POST` of a project: a name and a type, never a folder."""

    type: ProjectType


class ProjectOut(Out):
    id: str
    name: str
    type: ProjectType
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
