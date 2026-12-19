"""Reading the size of image files added from the app."""

import warnings
from typing import BinaryIO

from PIL import Image

PIXEL_LIMIT = 178_956_970
EXTENSIONS = {
    "JPEG": {"jpg", "jpeg"},
    "PNG": {"png"},
    "WEBP": {"webp"},
    "BMP": {"bmp"},
}
TURNED = {5, 6, 7, 8}  # EXIF orientations that turn the image by 90 degrees
ORIENTATION = 0x0112


class Unsupported(Exception):
    """The file is not a readable JPEG, PNG, WebP or BMP matching its extension."""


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
                    raise Unsupported
                if not 1 <= width * height <= PIXEL_LIMIT:
                    raise Unsupported
                if fmt == "PNG":
                    image.verify()  # checks every chunk's CRC
                    file.seek(0)
                    with Image.open(file) as again:
                        again.load()
                else:
                    image.load()
                turned = fmt == "JPEG" and _orientation(image) in TURNED
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise Unsupported from exc
    return (height, width) if turned else (width, height)


def _orientation(image: Image.Image) -> int | None:
    """The EXIF orientation, or `None` when it is missing or cannot be read."""
    try:
        return image.getexif().get(ORIENTATION)
    except Exception:  # noqa: BLE001 - unreadable EXIF never rejects the file
        return None
