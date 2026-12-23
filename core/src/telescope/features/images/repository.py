from sqlalchemy import Connection, text

from telescope.features.images.domain import UNLABELED, Image, ImagePage, ImageStats
from telescope.shared.errors import Conflict, NotFound


def _to_entity(row) -> Image:
    return Image(
        id=row.id,
        project_id=row.project_id,
        name=row.rel_path,
        width=row.width,
        height=row.height,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SqlImageRepository:
    """Images stored in the `images` table."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, id: str) -> Image:
        row = self._conn.execute(
            text("SELECT * FROM images WHERE id = :id"), {"id": id}
        ).first()
        if row is None:
            raise NotFound("Image not found.")
        return _to_entity(row)

    def add(self, image: Image) -> None:
        result = self._conn.execute(
            text(
                "INSERT INTO images (id, project_id, rel_path, width, height, "
                "status, created_at, updated_at) VALUES (:id, :project_id, :name, "
                ":width, :height, :status, :created_at, :updated_at) "
                "ON CONFLICT (project_id, rel_path) DO NOTHING"
            ),
            vars(image),
        )
        if result.rowcount == 0:
            raise Conflict(f"The image {image.name} is already stored.")

    def update(self, image: Image) -> None:
        result = self._conn.execute(
            text(
                "UPDATE images SET status = :status, updated_at = :updated_at "
                "WHERE id = :id"
            ),
            vars(image),
        )
        if result.rowcount == 0:
            raise NotFound("Image not found.")

    def names(self, project_id: str) -> list[str]:
        rows = self._conn.execute(
            text("SELECT rel_path FROM images WHERE project_id = :p"),
            {"p": project_id},
        )
        return [row.rel_path for row in rows]

    def page(
        self, project_id: str, status: str | None, cursor: str | None, limit: int
    ) -> ImagePage:
        sql = "SELECT * FROM images WHERE project_id = :p"
        params: dict = {"p": project_id, "limit": limit + 1}
        if status:
            sql += " AND status = :s"
            params["s"] = status
        if cursor:
            sql += " AND id > :c"
            params["c"] = cursor
        rows = list(self._conn.execute(text(sql + " ORDER BY id LIMIT :limit"), params))
        more = len(rows) > limit
        items = [_to_entity(r) for r in rows[:limit]]
        return ImagePage(items=items, next=items[-1].id if more else None)

    def count_by_status(self, project_id: str) -> dict[str, int]:
        return self.stats(project_id).counts

    def stats(self, project_id: str) -> ImageStats:
        return self._stats("WHERE i.project_id = :p", {"p": project_id}).get(
            project_id, ImageStats()
        )

    def stats_per_project(self) -> dict[str, ImageStats]:
        return self._stats("", {})

    def _stats(self, where: str, params: dict) -> dict[str, ImageStats]:
        """One grouped query by project and status, folded per project."""
        rows = self._conn.execute(
            text(
                "SELECT i.project_id, i.status, COUNT(*) AS n, MIN(i.id) AS first, "
                "MAX(i.updated_at) AS image_edit, MAX(a.updated_at) AS label_edit "
                "FROM images i LEFT JOIN annotations a ON a.image_id = i.id "
                f"{where} GROUP BY i.project_id, i.status"
            ),
            params,
        )
        stats: dict[str, ImageStats] = {}
        for row in rows:
            s = stats.setdefault(row.project_id, ImageStats())
            s.counts[row.status] = row.n
            s.cover_image_id = _first(s.cover_image_id, row.first)
            if row.status in UNLABELED:
                s.first_unlabeled_image_id = _first(
                    s.first_unlabeled_image_id, row.first
                )
            edits = [e for e in (s.last_edited_at, row.image_edit, row.label_edit) if e]
            s.last_edited_at = max(edits, default=None)
        return stats


def _first(current: str | None, candidate: str) -> str:
    return candidate if current is None else min(current, candidate)
