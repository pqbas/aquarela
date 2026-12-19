"""Use cases of images."""

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from aquarela.domain.errors import (
    InvalidInput,
    NameTaken,
    NotFound,
    StorageError,
    Unsupported,
)
from aquarela.domain.files import clean_name, name_key
from aquarela.domain.model import STATUSES, Image, ImagePage, ImageWithShapes
from aquarela.domain.ports import UnitOfWork
from aquarela.ids import new_id, now_ms


def list_images(
    uow: UnitOfWork,
    pid: str,
    status: str | None,
    cursor: str | None,
    limit: int,
    with_shapes: bool = False,
) -> ImagePage:
    """One page of images, with the shapes of each when `with_shapes` is set."""
    with uow:
        uow.projects.get(pid)
        page = uow.images.page(pid, status, cursor, limit)
        if with_shapes:
            shapes = uow.annotations.shapes_of([i.id for i in page.items])
            page.items = [
                ImageWithShapes(**vars(i), shapes=shapes.get(i.id, []))
                for i in page.items
            ]
        return page


def thumbnail(uow: UnitOfWork, iid: str) -> bytes:
    """The JPEG thumbnail of an image, made once and then read from the cache."""
    image, path = _locate(uow, iid)
    cached = uow.thumbnails.get(image.project_id, iid)
    if cached is not None:
        return cached
    try:
        data = uow.thumbnails.render(path, image.width, image.height)
    except Unsupported:
        raise NotFound("The file is no longer a readable image.") from None
    uow.thumbnails.put(image.project_id, iid, data)
    return data


def get_image(uow: UnitOfWork, iid: str) -> Image:
    with uow:
        return uow.images.get(iid)


def image_file(uow: UnitOfWork, iid: str) -> Path:
    """The file of an image, which must still be inside its project folder."""
    return _locate(uow, iid)[1]


def _locate(uow: UnitOfWork, iid: str) -> tuple[Image, Path]:
    with uow:
        image = uow.images.get(iid)
        project = uow.projects.get(image.project_id)
    return image, uow.files.locate(project.path, image.name)


def change_status(uow: UnitOfWork, iid: str, status: str) -> Image:
    if status not in STATUSES:
        raise InvalidInput(f"status: must be one of {', '.join(STATUSES)}")
    with uow:
        image = uow.images.get(iid)
        image.status = status
        image.updated_at = now_ms()
        uow.images.update(image)
        uow.commit()
        return image


@dataclass
class SentFile:
    """A file part of an upload: its name as sent, its size and its bytes."""

    name: str
    size: int
    file: BinaryIO


@dataclass
class Failure:
    file: str
    code: str
    message: str


@dataclass
class Upload:
    added: list[Image] = field(default_factory=list)
    failed: list[Failure] = field(default_factory=list)


_upload_lock = threading.Lock()


def add_images(
    uow: UnitOfWork, pid: str, files: list[SentFile], max_bytes: int
) -> Upload:
    """Copy each acceptable file into the project folder and store its row.

    Files are handled one by one, each in its own transaction, so one bad file
    never stops the others.
    """
    with uow:
        folder = uow.projects.get(pid).path
    result = Upload()
    with _upload_lock:  # one upload at a time, so two can never take one name
        taken = _taken_names(uow, pid, folder)
        for sent in files:
            try:
                image = _add_one(uow, pid, folder, sent, max_bytes, taken)
            except _Rejected as exc:
                result.failed.append(Failure(sent.name, exc.code, str(exc)))
            else:
                taken.add(name_key(image.name))
                result.added.append(image)
    return result


class _Rejected(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _taken_names(uow: UnitOfWork, pid: str, folder: str) -> set[str]:
    with uow:
        names = uow.images.names(pid)
    return {name_key(n) for n in names + uow.files.names(folder)}


def _add_one(
    uow: UnitOfWork,
    pid: str,
    folder: str,
    sent: SentFile,
    max_bytes: int,
    taken: set[str],
) -> Image:
    if sent.size > max_bytes:
        raise _Rejected("file_too_large", "The file is over the size limit.")
    name = clean_name(sent.name)
    unsupported = "Only JPEG, PNG, WebP and BMP images with a matching extension."
    if name is None:
        raise _Rejected("unsupported_file", unsupported)
    try:
        width, height = uow.files.size(sent.file, name)
    except Unsupported:
        raise _Rejected("unsupported_file", unsupported) from None
    if name_key(name) in taken:
        raise _Rejected("name_taken", "The project already has a file with that name.")
    now = now_ms()
    image = Image(new_id(), pid, name, width, height, "todo", now, now)
    try:
        uow.files.write(sent.file, folder, name)
    except NameTaken:
        raise _Rejected("name_taken", "The folder already has that name.") from None
    except StorageError:
        raise _Rejected("storage_error", "The file cannot be written.") from None
    try:
        with uow:
            uow.images.add(image)
            uow.commit()
    except Exception:  # noqa: BLE001 - whatever failed, drop the file
        uow.files.remove(folder, name)
        raise _Rejected("storage_error", "The image cannot be saved.") from None
    return image
