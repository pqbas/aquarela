from fastapi import APIRouter

from aquarela.api.deps import ImageExists, Uow
from aquarela.api.schemas import AnnotationsIn
from aquarela.services import annotations

router = APIRouter(prefix="/api/images/{iid}/annotations")


@router.get("")
def get_annotations(iid: str, uow: Uow) -> dict:
    saved = annotations.get_annotations(uow, iid)
    return {"version": saved.version, "shapes": saved.shapes}


@router.put("", dependencies=[ImageExists])
def put_annotations(iid: str, data: AnnotationsIn, uow: Uow) -> dict:
    saved = annotations.save_annotations(uow, iid, data.version, data.shape_dicts())
    return {"version": saved.version}
