"""Domain exceptions. `str(exc)` is a message for people."""


class DomainError(Exception):
    """Base class of every error the domain raises."""

    def details(self) -> dict[str, object]:
        """Fields for clients, added to the error object next to `code`."""
        return {}


class NotFound(DomainError):
    """The requested object does not exist."""


class InvalidInput(DomainError):
    """The input breaks a business rule."""


class Unsupported(InvalidInput):
    """The file is not a readable JPEG, PNG, WebP or BMP matching its extension."""


class StorageError(DomainError):
    """A project folder cannot be created or moved on disk."""


class Conflict(DomainError):
    """The change clashes with the stored state."""


class NameTaken(Conflict):
    """Another project, or class of the project, already has that name."""


class KeyTaken(Conflict):
    """Another class of the project already uses that key."""


class ClassInUse(Conflict):
    """Some label uses the class, so it cannot be deleted."""

    def __init__(self, message: str, shapes: int, images: int) -> None:
        super().__init__(message)
        self.shapes = shapes
        self.images = images

    def details(self) -> dict[str, object]:
        return {"details": {"shapes": self.shapes, "images": self.images}}


class VersionConflict(Conflict):
    """The annotations changed since the client read them."""
