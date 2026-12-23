"""Naming rules of the files and folders Telescope creates, following `docs/api.md`."""

import re
import unicodedata

MAX_LENGTH = 100
MAX_STEM = 100
UNSAFE = re.compile(r'[/\\:*?"<>|\x00-\x1f\x7f]')
RESERVED = {"con", "prn", "aux", "nul"} | {
    f"{kind}{n}" for kind in ("com", "lpt") for n in range(1, 10)
}


def folder_name(name: str) -> str:
    """A folder name for a project that is safe on every system."""
    safe = UNSAFE.sub("-", name).strip(". ")
    safe = safe[:MAX_LENGTH].strip(". ")
    if not safe or safe.split(".", 1)[0].rstrip(" ").lower() in RESERVED:
        return "project"
    return safe


def clean_name(sent: str) -> str | None:
    """The stored name of a sent file name, or `None` when it has no extension."""
    name = sent.replace("\\", "/").rsplit("/", 1)[-1]
    name = unicodedata.normalize("NFC", name)
    name = UNSAFE.sub("-", name).strip(". ")
    stem, dot, extension = name.rpartition(".")
    if not dot or not extension:
        return None
    stem = stem[:MAX_STEM].rstrip(". ")
    if not stem or stem.split(".", 1)[0].rstrip(" ").lower() in RESERVED:
        stem = "image"
    return f"{stem}.{extension}"


def name_key(name: str) -> str:
    """Names that are the same on a case-insensitive file system share a key."""
    return unicodedata.normalize("NFC", name).casefold()
