"""The folders Gazerbeam creates for its projects, under the projects root."""

import os
from pathlib import Path

from send2trash import send2trash

from gazerbeam.shared.errors import StorageError
from gazerbeam.shared.files import folder_name


class LocalProjectFolders:
    """Project folders on this machine's disk."""

    def create(self, name: str) -> str:
        return str(create_folder(name))

    def remove_empty(self, path: str) -> None:
        remove_empty_folder(Path(path))

    def trash(self, path: str) -> None:
        move_to_trash(Path(path))


def projects_root() -> Path:
    """`GAZERBEAM_PROJECTS_DIR`, or `~/gazerbeam`, as an absolute path."""
    return Path(os.environ.get("GAZERBEAM_PROJECTS_DIR") or "~/gazerbeam").expanduser()


def create_folder(name: str) -> Path:
    """Create a new, empty folder for a project named `name` and return it.

    An existing file or folder is never reused: ` 2`, ` 3`… are added instead.
    """
    try:
        root = projects_root()
        root.mkdir(parents=True, exist_ok=True)
        root = root.resolve()
        base = folder_name(name)
        for n in range(1, 10_000):
            folder = root / (base if n == 1 else f"{base} {n}")
            try:
                folder.mkdir()
            except FileExistsError:
                continue
            return folder
    except OSError as exc:
        raise StorageError("The project folder cannot be created.") from exc
    raise StorageError("The project folder cannot be created.")


def remove_empty_folder(folder: Path) -> None:
    """Undo `create_folder` when the project could not be saved."""
    try:
        folder.rmdir()
    except OSError:
        pass


def move_to_trash(folder: Path) -> None:
    """Send a project folder to the system's trash, or to `GAZERBEAM_TRASH_DIR`.

    A folder that is already gone needs no move. Nothing changes on failure.
    """
    if not folder.exists():
        return
    try:
        trash = os.environ.get("GAZERBEAM_TRASH_DIR")
        if trash:
            os.rename(folder, _free_path(Path(trash), folder.name))
        else:
            send2trash(folder)
    except OSError as exc:
        raise StorageError("The project folder cannot be sent to the trash.") from exc


def _free_path(parent: Path, name: str) -> Path:
    """`parent / name`, or with ` 2`, ` 3`… when that name is taken."""
    n = 1
    while (path := parent / (name if n == 1 else f"{name} {n}")).exists():
        n += 1
    return path
