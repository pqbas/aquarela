import json
from collections import Counter

from sqlalchemy import Connection, bindparam, text

from gazerbeam.features.annotations.domain import Annotations, Shape
from gazerbeam.shared.errors import VersionConflict
from gazerbeam.shared.ids import now_ms

STALE = "The annotations changed since you loaded them."


class SqlAnnotationRepository:
    """Shapes stored as one JSON document per image in the `annotations` table."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, image_id: str) -> Annotations:
        row = self._conn.execute(
            text("SELECT version, shapes FROM annotations WHERE image_id = :i"),
            {"i": image_id},
        ).first()
        if row is None:
            return Annotations(image_id)
        return Annotations(image_id, row.version, json.loads(row.shapes))

    def add(self, annotations: Annotations) -> None:
        self._save(
            "INSERT INTO annotations (image_id, version, shapes, updated_at) "
            "VALUES (:i, 1, :s, :now) ON CONFLICT (image_id) DO NOTHING",
            annotations,
        )

    def update(self, annotations: Annotations) -> None:
        self._save(
            "UPDATE annotations SET version = version + 1, shapes = :s, "
            "updated_at = :now WHERE image_id = :i AND version = :v",
            annotations,
        )

    def uses_class(self, class_id: str) -> bool:
        return bool(self.with_class(class_id))

    def with_class(self, class_id: str) -> list[Annotations]:
        """The LIKE narrows the scan to candidates; parsing confirms the match."""
        rows = self._conn.execute(
            text(
                "SELECT image_id, version, shapes FROM annotations "
                "WHERE shapes LIKE :pat ORDER BY image_id"
            ),
            {"pat": f"%{class_id}%"},
        )
        found = (Annotations(r.image_id, r.version, json.loads(r.shapes)) for r in rows)
        return [
            a for a in found if any(s.get("class_id") == class_id for s in a.shapes)
        ]

    def shape_counts(self, project_id: str) -> dict[str, int]:
        rows = self._conn.execute(
            text(
                "SELECT a.shapes FROM annotations a "
                "JOIN images i ON i.id = a.image_id WHERE i.project_id = :p"
            ),
            {"p": project_id},
        )
        return dict(
            Counter(s.get("class_id") for (shapes,) in rows for s in json.loads(shapes))
        )

    def shapes_of(self, image_ids: list[str]) -> dict[str, list[Shape]]:
        if not image_ids:
            return {}
        query = text(
            "SELECT image_id, shapes FROM annotations WHERE image_id IN :ids"
        ).bindparams(bindparam("ids", expanding=True))
        rows = self._conn.execute(query, {"ids": image_ids})
        return {row.image_id: json.loads(row.shapes) for row in rows}

    def _save(self, sql: str, annotations: Annotations) -> None:
        """Compare-and-set: the version check and the write are one statement."""
        params = {
            "i": annotations.image_id,
            "v": annotations.version,
            "s": json.dumps(annotations.shapes),
            "now": now_ms(),
        }
        if self._conn.execute(text(sql), params).rowcount != 1:
            raise VersionConflict(STALE)
        annotations.version += 1
