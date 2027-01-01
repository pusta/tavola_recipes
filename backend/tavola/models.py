from datetime import datetime
from uuid import uuid4

from sqlalchemy import Column, ForeignKey, String, Table, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tavola.db import Base, UTCDateTime, utcnow


def new_id() -> str:
    # Random IDs rather than counters, so a device can create a recipe before it reaches the server.
    return str(uuid4())


recipe_tags = Table(
    "recipe_tags",
    Base.metadata,
    Column("recipe_id", ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class Tag(Base):
    """A label the household puts on recipes, such as "Weeknight" or "Dessert"."""

    __tablename__ = "tags"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    # As first typed, for display.
    name: Mapped[str] = mapped_column(String(50))
    # The name without case or accents, so "Dessert" and "dessert" are one tag.
    key: Mapped[str] = mapped_column(String(50), unique=True)


class Recipe(Base):
    __tablename__ = "recipes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)

    # Where the recipe came from. Kept as written so the original is always credited.
    source_url: Mapped[str | None] = mapped_column(String(2000))
    # The link reduced to a comparable form, for spotting a recipe that was already imported.
    source_key: Mapped[str | None] = mapped_column(String(2000), index=True)
    author: Mapped[str | None] = mapped_column(String(200))
    # Set when the recipe was brought in from another app, as "app:id-in-that-app", so importing
    # the same backup again doesn't create a second copy.
    origin: Mapped[str | None] = mapped_column(String(100), unique=True)

    # The yield as the author wrote it ("Makes 24 cookies"), and the number to scale from.
    recipe_yield: Mapped[str | None] = mapped_column(String(200))
    servings: Mapped[int | None]

    # Unknown times stay empty rather than being guessed.
    prep_minutes: Mapped[int | None]
    cook_minutes: Mapped[int | None]
    total_minutes: Mapped[int | None]

    # Set while the recipe has a photo, and changed whenever the photo does, so that devices
    # holding the old picture fetch the new one.
    photo_version: Mapped[str | None] = mapped_column(String(16))

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    # The title, and everything a search looks through, without case or accents.
    search_title: Mapped[str] = mapped_column(Text, default="", server_default="")
    search_text: Mapped[str] = mapped_column(Text, default="", server_default="")

    tags: Mapped[list[Tag]] = relationship(secondary=recipe_tags, order_by=Tag.key, lazy="selectin")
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


class User(Base):
    """A member of the household. Everyone shares the one cookbook."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    # Stored lowercase, so sign-in ignores capitalization.
    username: Mapped[str] = mapped_column(String(50), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    # Admins can add and remove household members.
    is_admin: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class UserSession(Base):
    """One signed-in browser or app."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Only a hash is stored: a copy of the database can't be used to sign in.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_used_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(lazy="joined")
