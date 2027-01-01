from datetime import datetime
from uuid import uuid4

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tavola.db import Base, UTCDateTime, utcnow


def new_id() -> str:
    # Random IDs rather than counters, so a device can create a recipe before it reaches the server.
    return str(uuid4())


class Recipe(Base):
    __tablename__ = "recipes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)

    # Where the recipe came from. Kept as written so the original is always credited.
    source_url: Mapped[str | None] = mapped_column(String(2000))
    author: Mapped[str | None] = mapped_column(String(200))

    # The yield as the author wrote it ("Makes 24 cookies"), and the number to scale from.
    recipe_yield: Mapped[str | None] = mapped_column(String(200))
    servings: Mapped[int | None]

    # Unknown times stay empty rather than being guessed.
    prep_minutes: Mapped[int | None]
    cook_minutes: Mapped[int | None]
    total_minutes: Mapped[int | None]

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    ingredients: Mapped[list["Ingredient"]] = relationship(
        order_by="Ingredient.position", cascade="all, delete-orphan", passive_deletes=True
    )
    steps: Mapped[list["Step"]] = relationship(
        order_by="Step.position", cascade="all, delete-orphan", passive_deletes=True
    )


class _RecipeLine:
    """One line of a recipe, in order, optionally under a heading such as "For the sauce"."""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    position: Mapped[int]
    section: Mapped[str | None] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)


class Ingredient(_RecipeLine, Base):
    __tablename__ = "ingredients"

    recipe_id: Mapped[str] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)


class Step(_RecipeLine, Base):
    __tablename__ = "steps"

    recipe_id: Mapped[str] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)
