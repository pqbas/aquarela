from fastapi import APIRouter

from gazerbeam.deps import ImageExists, Uow
from gazerbeam.features.annotations import service as annotations
from gazerbeam.features.annotations.domain import Annotations
from gazerbeam.features.annotations.schemas import (
    AnnotationsIn,
    AnnotationsOut,
    VersionOut,
)

router = APIRouter(prefix="/api/images/{iid}/annotations")


@router.get("", response_model=AnnotationsOut)
def get_annotations(iid: str, uow: Uow) -> Annotations:
    return annotations.get_annotations(uow, iid)


@router.put("", dependencies=[ImageExists], response_model=VersionOut)
def put_annotations(iid: str, data: AnnotationsIn, uow: Uow) -> Annotations:
    return annotations.save_annotations(uow, iid, data.version, data.shape_dicts())
