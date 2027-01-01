"""Tags, and the folded text that searches look through.

Revision ID: 0006
Revises: 0005
"""

import unicodedata
from urllib.parse import urlsplit

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


# Copies of tavola.search as it was when this migration was written, so later changes to
# the app can't change what this migration does.
def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def _site(url: str | None) -> str:
    try:
        return (urlsplit(url or "").hostname or "").removeprefix("www.")
    except ValueError:
        return ""


def upgrade() -> None:
    op.create_table(
        "tags",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("key", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_tags"),
        sa.UniqueConstraint("key", name="uq_tags_key"),
    )
    op.create_table(
        "recipe_tags",
        sa.Column("recipe_id", sa.String(length=36), nullable=False),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["recipe_id"],
            ["recipes.id"],
            name="fk_recipe_tags_recipe_id_recipes",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["tags.id"], name="fk_recipe_tags_tag_id_tags", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("recipe_id", "tag_id", name="pk_recipe_tags"),
    )
    op.create_index("ix_recipe_tags_tag_id", "recipe_tags", ["tag_id"])
    for column in ("search_title", "search_text"):
        op.add_column("recipes", sa.Column(column, sa.Text(), server_default="", nullable=False))

    recipes = sa.table(
        "recipes",
        *(sa.column(c) for c in ("id", "title", "description", "author", "source_url")),
        sa.column("search_title"),
        sa.column("search_text"),
    )
    ingredients = sa.table(
        "ingredients", sa.column("recipe_id"), sa.column("position"), sa.column("text")
    )
    connection = op.get_bind()
    lines: dict[str, list[str]] = {}
    for recipe_id, text in connection.execute(
        sa.select(ingredients.c.recipe_id, ingredients.c.text).order_by(ingredients.c.position)
    ):
        lines.setdefault(recipe_id, []).append(text)
    rows = connection.execute(
        sa.select(
            recipes.c.id,
            recipes.c.title,
            recipes.c.description,
            recipes.c.author,
            recipes.c.source_url,
        )
    ).all()
    for recipe_id, title, description, author, source_url in rows:
        parts = [
            title,
            description or "",
            author or "",
            _site(source_url),
            *lines.get(recipe_id, []),
        ]
        connection.execute(
            recipes.update()
            .where(recipes.c.id == recipe_id)
            .values(
                search_title=_fold(title),
                search_text=_fold("\n".join(part for part in parts if part)),
            )
        )


def downgrade() -> None:
    op.drop_column("recipes", "search_text")
    op.drop_column("recipes", "search_title")
    op.drop_table("recipe_tags")
    op.drop_table("tags")
