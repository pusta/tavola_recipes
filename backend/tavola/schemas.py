from datetime import datetime
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
)


def _blank_to_none(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _http_url(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("Enter a full web address starting with http:// or https://")
    return value


def _text(max_length: int | None = None) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


Name = Annotated[str, _text(200)]
OptionalName = Annotated[Name | None, BeforeValidator(_blank_to_none)]
OptionalText = Annotated[Annotated[str, _text()] | None, BeforeValidator(_blank_to_none)]
OptionalUrl = Annotated[
    Annotated[str, _text(2000), AfterValidator(_http_url)] | None,
    BeforeValidator(_blank_to_none),
]
# A week, in minutes: long enough for any cure or ferment, short enough to catch typos.
Minutes = Annotated[int | None, Field(ge=0, le=10080)]


class Line(BaseModel):
    """An ingredient or a step, exactly as written."""

    model_config = ConfigDict(from_attributes=True)

    section: OptionalName = None
    text: Annotated[str, _text()]


class RecipeIn(BaseModel):
    title: Name
    description: OptionalText = None
    source_url: OptionalUrl = None
    author: OptionalName = None
    recipe_yield: OptionalName = None
    servings: Annotated[int | None, Field(ge=1, le=1000)] = None
    prep_minutes: Minutes = None
    cook_minutes: Minutes = None
    total_minutes: Minutes = None
    ingredients: Annotated[list[Line], Field(max_length=500)] = []
    steps: Annotated[list[Line], Field(max_length=500)] = []


class RecipeSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str | None
    source_url: str | None
    author: str | None
    total_minutes: int | None
    created_at: datetime
    updated_at: datetime


class RecipeOut(RecipeSummary):
    recipe_yield: str | None
    servings: int | None
    prep_minutes: int | None
    cook_minutes: int | None
    ingredients: list[Line]
    steps: list[Line]


class RecipePage(BaseModel):
    items: list[RecipeSummary]
    total: int
