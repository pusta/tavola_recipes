"""Where a recipe came from when it was imported from another app.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("recipes") as batch:
        batch.add_column(sa.Column("origin", sa.String(length=100), nullable=True))
        batch.create_unique_constraint("uq_recipes_origin", ["origin"])


def downgrade() -> None:
    with op.batch_alter_table("recipes") as batch:
        batch.drop_constraint("uq_recipes_origin", type_="unique")
        batch.drop_column("origin")
