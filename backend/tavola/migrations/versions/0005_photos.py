"""Which version of its photo a recipe has, if any.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("recipes", sa.Column("photo_version", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("recipes", "photo_version")
