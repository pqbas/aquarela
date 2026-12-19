from fastapi import APIRouter

from aquarela.api.deps import ImageExists, Uow
from aquarela.api.schemas import AnnotationsIn, AnnotationsOut, VersionOut
from aquarela.domain.model import Annotations
from aquarela.services import annotations

router = APIRouter(prefix="/api/images/{iid}/annotations")


@router.get("", response_model=AnnotationsOut)
def get_annotations(iid: str, uow: Uow) -> Annotations:
    return annotations.get_annotations(uow, iid)


@router.put("", dependencies=[ImageExists], response_model=VersionOut)
def put_annotations(iid: str, data: AnnotationsIn, uow: Uow) -> Annotations:
    return annotations.save_annotations(uow, iid, data.version, data.shape_dicts())
