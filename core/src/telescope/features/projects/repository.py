from sqlalchemy import Connection, text

from telescope.features.projects.domain import Project
from telescope.shared.errors import NotFound


def _to_entity(row) -> Project:
    return Project(
        id=row.id,
        name=row.name,
        path=row.root_path,
        created_at=row.created_at,
        updated_at=row.updated_at,
        owns_folder=bool(row.owns_folder),
        type=row.type,
    )


class SqlProjectRepository:
    """Projects stored in the `projects` table."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, id: str) -> Project:
        row = self._conn.execute(
            text("SELECT * FROM projects WHERE id = :id"), {"id": id}
        ).first()
        if row is None:
            raise NotFound("Project not found.")
        return _to_entity(row)

    def get_all(self) -> list[Project]:
        rows = self._conn.execute(text("SELECT * FROM projects ORDER BY id"))
        return [_to_entity(r) for r in rows]

    def add(self, project: Project) -> None:
        self._conn.execute(
            text(
                "INSERT INTO projects "
                "(id, name, type, root_path, owns_folder, created_at, updated_at) "
                "VALUES (:id, :name, :type, :path, :owns_folder, :created_at, "
                ":updated_at)"
            ),
            vars(project),
        )

    def update(self, project: Project) -> None:
        result = self._conn.execute(
            text(
                "UPDATE projects SET name = :name, updated_at = :updated_at "
                "WHERE id = :id"
            ),
            vars(project),
        )
        if result.rowcount == 0:
            raise NotFound("Project not found.")

    def delete(self, id: str) -> None:
        result = self._conn.execute(
            text("DELETE FROM projects WHERE id = :id"), {"id": id}
        )
        if result.rowcount == 0:
            raise NotFound("Project not found.")
