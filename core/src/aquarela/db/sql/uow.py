from sqlalchemy import Engine
from typing_extensions import Self

from aquarela.db.sql.annotations import SqlAnnotationRepository
from aquarela.db.sql.classes import SqlClassRepository
from aquarela.db.sql.images import SqlImageRepository
from aquarela.db.sql.projects import SqlProjectRepository
from aquarela.storage.files import LocalImageFiles
from aquarela.storage.folders import LocalProjectFolders
from aquarela.storage.thumbnails import LocalThumbnails


class SqlUnitOfWork:
    """One connection and transaction shared by every repository.

    Leaving the `with` block without `commit()` rolls the transaction back.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self.folders = LocalProjectFolders()
        self.files = LocalImageFiles()
        self.thumbnails = LocalThumbnails()

    def __enter__(self) -> Self:
        self._conn = self._engine.connect()
        self._tx = self._conn.begin()
        self.projects = SqlProjectRepository(self._conn)
        self.classes = SqlClassRepository(self._conn)
        self.images = SqlImageRepository(self._conn)
        self.annotations = SqlAnnotationRepository(self._conn)
        return self

    def __exit__(self, *exc: object) -> None:
        if self._tx.is_active:
            self._tx.rollback()
        self._conn.close()

    def commit(self) -> None:
        self._tx.commit()

    def rollback(self) -> None:
        self._tx.rollback()
