"""Small JPEG copies of images for the project grid, kept in Gazerbeam's cache."""

import io
import os
import shutil
import tempfile
import warnings
from pathlib import Path

from PIL import Image, ImageOps

from gazerbeam.shared.errors import Unsupported

LONGER_SIDE = 384
ALPHA_MODES = {"RGBA", "LA", "PA", "RGBa", "La"}


def cache_root() -> Path:
    """`GAZERBEAM_CACHE_DIR`, or `~/.gazerbeam/cache`, read on every call."""
    configured = os.environ.get("GAZERBEAM_CACHE_DIR")
    return Path(configured or "~/.gazerbeam/cache").expanduser() / "thumbnails"


class LocalThumbnails:
    """JPEG thumbnails made with Pillow and cached on this machine's disk."""

    def get(self, project_id: str, image_id: str) -> bytes | None:
        try:
            return _cached_path(project_id, image_id).read_bytes()
        except OSError:
            return None

    def render(self, path: Path, width: int, height: int) -> bytes:
        """The thumbnail of the file at `path`, or `Unsupported`."""
        try:
            return render(path, width, height)
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            raise Unsupported(path.name) from None

    def put(self, project_id: str, image_id: str, data: bytes) -> None:
        store(_cached_path(project_id, image_id), data)

    def remove_project(self, project_id: str) -> None:
        """Forget the thumbnails of a deleted project. Failing here is harmless."""
        shutil.rmtree(cache_root() / project_id, ignore_errors=True)


def _cached_path(project_id: str, image_id: str) -> Path:
    return cache_root() / project_id / f"{image_id}.jpg"


def thumbnail_size(width: int, height: int) -> tuple[int, int]:
    """Scale so the longer side is 384, rounding halves up, never below 1."""
    longer = max(width, height)
    if longer <= LONGER_SIDE:
        return width, height

    def scale(side: int) -> int:
        return max(1, (2 * side * LONGER_SIDE + longer) // (2 * longer))

    return scale(width), scale(height)


def render(path: Path, width: int, height: int) -> bytes:
    """The JPEG thumbnail of the file at `path`, shown `width` by `height`.

    Raises `OSError`, `ValueError` or `SyntaxError` when it is not an image.
    Big JPEGs are decoded at a reduced scale (`draft`), which is much faster.
    """
    size = thumbnail_size(width, height)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", Image.DecompressionBombWarning)
        with Image.open(path) as image:
            if image.format == "JPEG":
                turned = (image.width, image.height) != (width, height)
                image.draft(image.mode, (size[1], size[0]) if turned else size)
                upright = ImageOps.exif_transpose(image)
            else:
                image.load()
                upright = image
            rgb = _to_rgb(upright)
    out = io.BytesIO()
    rgb.resize(size, Image.Resampling.LANCZOS, reducing_gap=3.0).save(
        out, "JPEG", quality=85
    )
    return out.getvalue()


def _to_rgb(image: Image.Image) -> Image.Image:
    """8-bit RGB: 16-bit values keep their top 8 bits, transparency goes on white."""
    if image.mode.startswith("I") or image.mode == "F":
        image = image.convert("I").point(lambda v: v / 256).convert("L")
    if image.mode in ALPHA_MODES or "transparency" in image.info:
        rgba = image.convert("RGBA")
        white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(white, rgba).convert("RGB")
    return image.convert("RGB")


def store(target: Path, data: bytes) -> None:
    """Write atomically; a cache that cannot be written is simply skipped."""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-")
        with os.fdopen(fd, "wb") as file:
            file.write(data)
        os.replace(temp, target)
    except OSError:
        pass
