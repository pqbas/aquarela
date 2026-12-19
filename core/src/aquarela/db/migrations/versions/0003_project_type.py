"""projects have a type: detection, segmentation or classification

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"

CHECK = "type IN ('detection', 'segmentation', 'classification')"


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("type", sa.Text, nullable=False, server_default="detection"),
    )
    with op.batch_alter_table("projects") as batch:
        batch.alter_column("type", existing_type=sa.Text, server_default=None)
        batch.create_check_constraint("projects_type", CHECK)


def downgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.drop_constraint("projects_type", type_="check")
        batch.drop_column("type")
