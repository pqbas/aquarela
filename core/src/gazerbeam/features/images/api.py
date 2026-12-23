import io
import re
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from starlette.datastructures import FormData, UploadFile
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException

from gazerbeam.deps import ProjectExists, Uow
from gazerbeam.features.images import service as images
from gazerbeam.features.images.domain import Image, ImagePage
from gazerbeam.features.images.schemas import (
    ImageOut,
    ImagePageOut,
    PageQuery,
    StatusIn,
    UploadOut,
)
from gazerbeam.shared.errors import InvalidInput

router = APIRouter(prefix="/api")

THUMBNAIL_CACHE = "private, max-age=31536000, immutable"


@router.get(
    "/projects/{pid}/images",
    dependencies=[ProjectExists],
    response_model=ImagePageOut,
    response_model_exclude_unset=True,
)
def list_images(pid: str, q: Annotated[PageQuery, Query()], uow: Uow) -> ImagePage:
    return images.list_images(uow, pid, *q.page, with_shapes=bool(q.include))


@router.get("/images/{iid}/thumbnail")
def image_thumbnail(iid: str, uow: Uow) -> Response:
    return Response(
        images.thumbnail(uow, iid),
        media_type="image/jpeg",
        headers={"Cache-Control": THUMBNAIL_CACHE},
    )


@router.get("/images/{iid}/file")
def image_file(iid: str, uow: Uow) -> FileResponse:
    return FileResponse(images.image_file(uow, iid))


@router.patch("/images/{iid}", response_model=ImageOut)
def change_status(iid: str, data: StatusIn, uow: Uow) -> Image:
    return images.change_status(uow, iid, data.status)


# Browsers send `"` and control characters of a file name as `%22`, `%0D`…
_ESCAPED = re.compile(r"%(2[2]|[01][0-9A-Fa-f]|7[Ff])")


def _sent_name(part: UploadFile | str) -> str:
    if isinstance(part, str):  # a part with an empty file name arrives as text
        return ""
    return _ESCAPED.sub(lambda m: chr(int(m.group(1), 16)), part.filename or "")


async def _read_form(request: Request, max_files: int) -> FormData:
    """The multipart body, with only `files` parts and at most `max_files`."""
    content_type = request.headers.get("content-type", "")
    if not content_type.lower().startswith("multipart/form-data"):
        raise InvalidInput("The body must be multipart/form-data.")
    try:
        form = await request.form(max_files=max_files, max_fields=max_files)
    except (MultiPartException, HTTPException):  # too many parts, or malformed
        raise InvalidInput(
            f"The body must be multipart with at most {max_files} files."
        ) from None
    keys = [key for key, _ in form.multi_items()]
    if not keys or any(key != "files" for key in keys):
        await form.close()
        raise InvalidInput("The body must have only parts named files.")
    return form


def _sent_file(part: UploadFile | str) -> images.SentFile:
    if isinstance(part, str):
        data = part.encode()
        return images.SentFile("", len(data), io.BytesIO(data))
    return images.SentFile(_sent_name(part), part.size or 0, part.file)


@router.post(
    "/projects/{pid}/images", dependencies=[ProjectExists], response_model=UploadOut
)
async def add_images(pid: str, request: Request, uow: Uow) -> images.Upload:
    limits = request.app.state.upload_limits
    form = await _read_form(request, limits.files)
    try:
        files = [_sent_file(part) for _, part in form.multi_items()]
        result = await run_in_threadpool(
            images.add_images, uow, pid, files, limits.bytes
        )
    finally:
        await form.close()
    return result
