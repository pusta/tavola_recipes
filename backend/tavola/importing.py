"""Turns a recipe web page into a draft for the cook to review."""

import re
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ValidationError
from recipe_scrapers import scrape_html

from tavola.schemas import Line, RecipeIn

_WHITESPACE = re.compile(r"\s+")


class NotARecipe(Exception):
    """The page has no recipe we can read."""


class ImportedRecipe(BaseModel):
    # Not saved yet: the same shape the cook submits after reviewing it.
    recipe: RecipeIn
    # Parts the page didn't provide, which the cook is asked to fill in.
    missing: list[Literal["ingredients", "steps"]]


def _clean(value: object, max_length: int | None = None) -> str | None:
    if not isinstance(value, str):
        return None
    text = _WHITESPACE.sub(" ", value).strip()
    return text[:max_length].rstrip() or None if max_length else text or None


def _heading(value: object) -> str | None:
    # Sites often write "For the sauce:"; the colon is punctuation, not part of the name.
    text = _clean(value, 200)
    return text.rstrip(":").rstrip() or None if text else None


def _ask[T](getter: Callable[[], T]) -> T | None:
    """Scrapers raise for anything a page doesn't state. Treat all of that as "unknown"."""
    try:
        return getter()
    except Exception:
        # Site-specific scrapers fail in many ways; none of them should sink the whole import.
        return None


def _minutes(value: object) -> int | None:
    # Zero is how many sites say "not filled in", so it is left blank rather than shown as 0 min.
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return int(value) if 0 < value <= 10080 else None


def _servings(recipe_yield: str | None) -> int | None:
    """Reads "6 servings" or "Serves 6" as 6, but leaves "24 cookies" alone."""
    if not recipe_yield:
        return None
    match = re.fullmatch(
        r"(?:serves\s+)?(\d{1,3})(?:\s+(?:servings?|people|persons?))?", recipe_yield, re.I
    )
    count = int(match.group(1)) if match else 0
    return count if 1 <= count <= 1000 else None


def _ingredients(scraper) -> list[Line]:
    lines: list[Line] = []
    for group in _ask(scraper.ingredient_groups) or []:
        section = _heading(getattr(group, "purpose", None))
        for text in getattr(group, "ingredients", None) or []:
            if cleaned := _clean(text):
                lines.append(Line(section=section, text=cleaned))
    if not lines:
        lines = [Line(text=t) for raw in _ask(scraper.ingredients) or [] if (t := _clean(raw))]
    return lines


def _step_text(step: object) -> str | None:
    if isinstance(step, str):
        return _clean(step)
    if isinstance(step, dict):
        return _clean(step.get("text")) or _clean(step.get("name"))
    return None


def _sectioned_steps(scraper) -> list[Line]:
    """Steps straight from the page's structured data, which keeps headings like "For the sauce".

    The scraper's own list flattens those headings into steps.
    """
    data = getattr(getattr(scraper, "schema", None), "data", None)
    instructions = data.get("recipeInstructions") if isinstance(data, dict) else None
    if not isinstance(instructions, list):
        return []
    if not any(isinstance(i, dict) and i.get("@type") == "HowToSection" for i in instructions):
        return []
    lines: list[Line] = []
    for item in instructions:
        if isinstance(item, dict) and item.get("@type") == "HowToSection":
            section = _heading(item.get("name"))
            steps = item.get("itemListElement")
            for step in steps if isinstance(steps, list) else [steps]:
                if text := _step_text(step):
                    lines.append(Line(section=section, text=text))
        elif text := _step_text(item):
            lines.append(Line(text=text))
    return lines


def _steps(scraper) -> list[Line]:
    return _sectioned_steps(scraper) or [
        Line(text=t) for raw in _ask(scraper.instructions_list) or [] if (t := _clean(raw))
    ]


def _source_url(scraper, page_url: str) -> str:
    # Prefer the address the page names as its own: it has no tracking or print-view clutter.
    canonical = _clean(_ask(scraper.canonical_url), 2000)
    if canonical and canonical.startswith(("http://", "https://")):
        return canonical
    return page_url


def _photo_url(scraper) -> str | None:
    url = _clean(_ask(scraper.image))
    if url and url.startswith(("http://", "https://")) and len(url) <= 2000:
        return url
    return None


def read_recipe(html: str, page_url: str) -> ImportedRecipe:
    try:
        scraper = scrape_html(html, org_url=page_url, supported_only=False)
    except Exception as error:  # every failure here means the same thing to the cook
        raise NotARecipe(str(error)) from error

    ingredients = _ingredients(scraper)[:500]
    steps = _steps(scraper)[:500]
    title = _clean(_ask(scraper.title), 200)
    if not title or not (ingredients or steps):
        raise NotARecipe("No recipe found on the page")

    recipe_yield = _clean(_ask(scraper.yields), 200)
    try:
        recipe = RecipeIn(
            title=title,
            description=_clean(_ask(scraper.description)),
            source_url=_source_url(scraper, page_url),
            author=_clean(_ask(scraper.author), 200),
            recipe_yield=recipe_yield,
            servings=_servings(recipe_yield),
            prep_minutes=_minutes(_ask(scraper.prep_time)),
            cook_minutes=_minutes(_ask(scraper.cook_time)),
            total_minutes=_minutes(_ask(scraper.total_time)),
            ingredients=ingredients,
            steps=steps,
            photo_url=_photo_url(scraper),
        )
    except ValidationError as error:
        raise NotARecipe(str(error)) from error

    missing: list[Literal["ingredients", "steps"]] = []
    if not ingredients:
        missing.append("ingredients")
    if not steps:
        missing.append("steps")
    return ImportedRecipe(recipe=recipe, missing=missing)
