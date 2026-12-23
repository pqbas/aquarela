"""Image files in project folders: reading their size, writing and finding them."""

import os
import shutil
import warnings
from pathlib import Path
from typing import BinaryIO

from PIL import Image

from gazerbeam.shared.errors import NameTaken, NotFound, StorageError, Unsupported
from gazerbeam.shared.ids import new_id

PIXEL_LIMIT = 178_956_970
EXTENSIONS = {
    "JPEG": {"jpg", "jpeg"},
    "PNG": {"png"},
    "WEBP": {"webp"},
    "BMP": {"bmp"},
}
TURNED = {5, 6, 7, 8}  # EXIF orientations that turn the image by 90 degrees
ORIENTATION = 0x0112


class LocalImageFiles:
    """Image files on this machine's disk."""

    def names(self, folder: str) -> list[str]:
        """Every name in the folder, or `StorageError` if it cannot be read."""
        if not Path(folder).is_dir():
            raise StorageError("The project folder is missing.")
        try:
            return os.listdir(folder)
        except OSError as exc:
            raise StorageError("The project folder cannot be read.") from exc

    def size(self, file: BinaryIO, name: str) -> tuple[int, int]:
        return image_size(file, name)

    def write(self, source: BinaryIO, folder: str, name: str) -> None:
        """Write a new file, or `NameTaken` if the name exists in any letter case."""
        try:
            _write(source, Path(folder), name)
        except FileExistsError:
            raise NameTaken(name) from None
        except OSError as exc:
            raise StorageError(name) from exc

    def remove(self, folder: str, name: str) -> None:
        (Path(folder) / name).unlink(missing_ok=True)

    def locate(self, folder: str, name: str) -> Path:
        """The file, which must still be inside its folder, or `NotFound`."""
        root = Path(folder)
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise NotFound("The file is missing on disk.")
        return path


def image_size(file: BinaryIO, name: str) -> tuple[int, int]:
    """Width and height as a browser shows them, or `Unsupported`."""
    extension = name.rsplit(".", 1)[-1].lower()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            file.seek(0)
            with Image.open(file) as image:
                fmt, (width, height) = image.format, image.size
                if extension not in EXTENSIONS.get(fmt or "", set()):
                    raise Unsupported(name)
                if not 1 <= width * height <= PIXEL_LIMIT:
                    raise Unsupported(name)
                if fmt == "PNG":
                    image.verify()  # checks every chunk's CRC
                    file.seek(0)
                    with Image.open(file) as again:
                        again.load()
                else:
                    image.load()
                turned = fmt == "JPEG" and _orientation(image) in TURNED
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise Unsupported(name) from exc
    return (height, width) if turned else (width, height)


def _orientation(image: Image.Image) -> int | None:
    """The EXIF orientation, or `None` when it is missing or cannot be read."""
    try:
        return image.getexif().get(ORIENTATION)
    except Exception:  # noqa: BLE001 - unreadable EXIF never rejects the file
        return None


def _write(source: BinaryIO, folder: Path, name: str) -> None:
    """Write under a temporary name, then claim `name` without overwriting."""
    temp = folder / f".gazerbeam-{new_id()}"
    final = folder / name
    try:
        source.seek(0)
        with open(temp, "xb") as out:
            shutil.copyfileobj(source, out)
        try:
            os.link(temp, final)  # fails if the name exists, in any letter case
        except FileExistsError:
            raise
        except OSError:  # no hard links on this disk: claim the name, then move
            os.close(os.open(final, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            os.replace(temp, final)
    finally:
        temp.unlink(missing_ok=True)
