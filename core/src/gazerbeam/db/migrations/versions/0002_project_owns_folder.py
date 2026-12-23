"""projects own the folder Gazerbeam created for them

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    # A plain ADD COLUMN: recreating `projects` would cascade into its children.
    op.add_column(
        "projects",
        sa.Column("owns_folder", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "projects_owned_folder",
        "projects",
        ["root_path"],
        unique=True,
        sqlite_where=sa.text("owns_folder"),
        postgresql_where=sa.text("owns_folder"),
    )


def downgrade() -> None:
    op.drop_index("projects_owned_folder", table_name="projects")
    with op.batch_alter_table("projects") as batch:
        batch.drop_column("owns_folder")
