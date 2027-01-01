"""A comparable form of each recipe's source link, for spotting duplicates on import.

Revision ID: 0003
Revises: 0002
"""

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_TRACKING_NAMES = {"fbclid", "gclid", "msclkid", "mc_cid", "mc_eid", "igshid", "ref", "ref_src"}


def _source_key(url: str) -> str | None:
    # A copy of tavola.sources.source_key as it was when this migration was written,
    # so later changes to the app can't change what this migration does.
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    if not host:
        return None
    if parts.port and parts.port not in (80, 443):
        host = f"{host}:{parts.port}"
    query = urlencode(
        sorted(
            (name, value)
            for name, value in parse_qsl(parts.query, keep_blank_values=True)
            if name.lower() not in _TRACKING_NAMES and not name.lower().startswith("utm_")
        )
    )
    return urlunsplit(("", host, parts.path.rstrip("/"), query, "")).removeprefix("//")


def upgrade() -> None:
    op.add_column("recipes", sa.Column("source_key", sa.String(length=2000), nullable=True))
    op.create_index("ix_recipes_source_key", "recipes", ["source_key"])

    recipes = sa.table("recipes", sa.column("id"), sa.column("source_url"), sa.column("source_key"))
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(recipes.c.id, recipes.c.source_url).where(recipes.c.source_url.is_not(None))
    ).all()
    for recipe_id, source_url in rows:
        try:
            key = _source_key(source_url)
        except ValueError:
            key = None
        connection.execute(recipes.update().where(recipes.c.id == recipe_id).values(source_key=key))


def downgrade() -> None:
    op.drop_index("ix_recipes_source_key", table_name="recipes")
    op.drop_column("recipes", "source_key")
