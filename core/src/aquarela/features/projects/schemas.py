from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

from aquarela.features.projects.domain import ProjectSummary
from aquarela.shared.schemas import NonBlank, Out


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
