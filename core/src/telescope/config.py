"""Settings read from the environment."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    files: int
    bytes: int


def limits_from_env() -> Limits:
    """`TELESCOPE_MAX_UPLOAD_FILES` and `TELESCOPE_MAX_UPLOAD_BYTES`, for tests."""
    return Limits(
        files=int(os.environ.get("TELESCOPE_MAX_UPLOAD_FILES") or 100),
        bytes=int(os.environ.get("TELESCOPE_MAX_UPLOAD_BYTES") or 104_857_600),
    )
