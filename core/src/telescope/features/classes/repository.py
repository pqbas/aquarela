from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError

from telescope.features.classes.domain import LabelClass
from telescope.shared.errors import KeyTaken, NameTaken, NotFound

NAME_TAKEN = "Another class already has that name."
KEY_TAKEN = "Another class already uses that key."


def _to_entity(row) -> LabelClass:
    return LabelClass(
        id=row.id,
        project_id=row.project_id,
        name=row.name,
        color=row.color,
        key=row.hotkey,
        position=row.position,
    )


class SqlClassRepository:
    """Label classes stored in the `classes` table."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, id: str) -> LabelClass:
        row = self._conn.execute(
            text("SELECT * FROM classes WHERE id = :id"), {"id": id}
        ).first()
        if row is None:
            raise NotFound("Class not found.")
        return _to_entity(row)

    def get_all(self, project_id: str) -> list[LabelClass]:
        rows = self._conn.execute(
            text("SELECT * FROM classes WHERE project_id = :p ORDER BY position, id"),
            {"p": project_id},
        )
        return [_to_entity(r) for r in rows]

    def add(self, label_class: LabelClass) -> None:
        self._check_unique(label_class)
        self._write(
            "INSERT INTO classes (id, project_id, name, color, hotkey, position) "
            "VALUES (:id, :project_id, :name, :color, :key, :position)",
            label_class,
        )

    def update(self, label_class: LabelClass) -> None:
        self._check_unique(label_class)
        result = self._write(
            "UPDATE classes SET name = :name, color = :color, hotkey = :key, "
            "position = :position WHERE id = :id",
            label_class,
        )
        if result.rowcount == 0:
            raise NotFound("Class not found.")

    def delete(self, id: str) -> None:
        result = self._conn.execute(
            text("DELETE FROM classes WHERE id = :id"), {"id": id}
        )
        if result.rowcount == 0:
            raise NotFound("Class not found.")

    def _check_unique(self, label_class: LabelClass) -> None:
        """Raise `NameTaken` or `KeyTaken` before the unique constraints fail."""
        rows = self._conn.execute(
            text(
                "SELECT name, hotkey FROM classes WHERE project_id = :project_id "
                "AND id <> :id AND (name = :name OR hotkey = :key)"
            ),
            vars(label_class),
        ).all()
        if any(r.name == label_class.name for r in rows):
            raise NameTaken(NAME_TAKEN)
        if rows:
            raise KeyTaken(KEY_TAKEN)

    def _write(self, sql: str, label_class: LabelClass):
        try:
            return self._conn.execute(text(sql), vars(label_class))
        except IntegrityError as exc:
            raise NameTaken(NAME_TAKEN) from exc
