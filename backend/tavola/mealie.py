"""Reads the recipes out of a Mealie backup (the .zip made under Settings > Backups).

Covers the recipe itself: title, description, source, yield, times, ingredients, steps, recipe
notes, the recipe's photo, and its tags and categories (both become tags). Ratings, favorites
and meal plans are not read yet.
"""

import json
import re
import zipfile
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from fractions import Fraction
from typing import BinaryIO

from pydantic import ValidationError

from tavola.schemas import Line, RecipeIn

DATABASE_FILE = "database.json"
# Far above any real cookbook's database, and a bound on what a crafted zip can make us read.
MAX_DATABASE_BYTES = 500 * 1024 * 1024
MAX_PHOTO_BYTES = 20 * 1024 * 1024
# Where Mealie keeps each recipe's own photo, as opposed to its thumbnails and timeline pictures.
_PHOTO_MEMBER = re.compile(r"data/recipes/([^/]+)/images/original\.\w+")


class NotABackup(Exception):
    """The file isn't a Mealie backup we can read."""


@dataclass
class ForeignRecipe:
    # Identifies the recipe in the app it came from, so importing the same backup twice is safe.
    origin: str
    title: str
    # None when the recipe couldn't be converted; `problem` then says why.
    recipe: RecipeIn | None
    created_at: datetime | None = None
    problem: str | None = None
    # Reads the recipe's photo out of the backup, or returns None if it has none.
    # Only usable while the backup is still being read.
    load_photo: Callable[[], bytes | None] = lambda: None


def _text(value: object) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _one_line(value: object) -> str | None:
    # Tavola keeps each ingredient and step on a single line.
    text = _text(value)
    return " ".join(text.split()) or None if text else None


def _heading(value: object) -> str | None:
    text = _one_line(value)
    return text[:200].rstrip(":").rstrip() or None if text else None


def _quantity(value: float) -> str:
    """0.5 becomes "1/2" and 1.75 becomes "1 3/4", the way a cook would write it."""
    # Only the fractions found on measuring cups and spoons; anything else stays a decimal.
    candidates = (Fraction(round(value * d), d) for d in (1, 2, 3, 4, 8, 16))
    fraction = min(candidates, key=lambda f: (abs(float(f) - value), f.denominator))
    if abs(float(fraction) - value) > 0.005:
        return f"{value:g}"
    whole, rest = divmod(fraction, 1)
    if not rest:
        return str(whole)
    return f"{whole} {rest}" if whole else str(rest)


def _name(row: dict | None, quantity: float) -> str | None:
    if not row:
        return None
    if row.get("use_abbreviation") and _text(row.get("abbreviation")):
        plural = _text(row.get("plural_abbreviation"))
        return plural if plural and quantity > 1 else _text(row.get("abbreviation"))
    plural = _text(row.get("plural_name"))
    return plural if plural and quantity > 1 else _text(row.get("name"))


def _ingredient(row: dict, units: dict, foods: dict) -> str | None:
    # What the author wrote is better than anything rebuilt from Mealie's parsed pieces.
    if original := _one_line(row.get("original_text")):
        return original
    note = _one_line(row.get("note"))
    unit = units.get(row.get("unit_id"))
    food = foods.get(row.get("food_id"))
    if not unit and not food:
        return note
    quantity = row.get("quantity")
    quantity = float(quantity) if isinstance(quantity, int | float) else 0.0
    parts = [_quantity(quantity) if quantity > 0 else None, _name(unit, quantity), _name(food, 1)]
    text = " ".join(part for part in parts if part)
    return f"{text}, {note}" if text and note else text or note


_REDUNDANT_HEADINGS = {"ingredients", "instructions", "directions", "steps", "method"}


def _lines(rows: list[dict], text_of) -> list[Line]:
    """A title on a Mealie ingredient or step starts a section that runs until the next title."""
    lines: list[Line] = []
    section: str | None = None
    for row in sorted(rows, key=lambda r: r.get("position") or 0):
        section = _heading(row.get("title")) or section
        if text := text_of(row):
            lines.append(Line(section=section, text=text))
    # A lone heading that only repeats the name of the list adds nothing.
    sections = {line.section for line in lines}
    if len(sections) == 1 and (next(iter(sections)) or "").lower() in _REDUNDANT_HEADINGS:
        lines = [Line(text=line.text) for line in lines]
    return lines[:500]


_UNIT_MINUTES = {"d": 1440, "h": 60, "m": 1}
_DURATION_PART = re.compile(r"(\d+(?:\.\d+)?)(?:\s+(\d+)/(\d+))?\s*([dhm])", re.I)
_VULGAR = {"¼": " 1/4", "½": " 1/2", "¾": " 3/4", "⅓": " 1/3", "⅔": " 2/3"}


def _minutes_from_text(value: object) -> int | None:
    """Reads times written like "2 hours 5 minutes", "1½ hours" or "3:55".

    Anything vaguer, such as a range, is left blank rather than guessed.
    """
    text = _text(value)
    if not text:
        return None
    if clock := re.fullmatch(r"(\d{1,2}):(\d{2})", text):
        return int(clock.group(1)) * 60 + int(clock.group(2))
    for symbol, spelled in _VULGAR.items():
        text = text.replace(symbol, spelled)
    if re.search(r"\d\s*(?:-|–|to)\s*\d", text):
        return None
    total = 0.0
    rest = text
    for match in _DURATION_PART.finditer(text):
        number = float(match.group(1))
        if match.group(2):
            number += int(match.group(2)) / int(match.group(3))
        total += number * _UNIT_MINUTES[match.group(4).lower()]
        rest = rest.replace(match.group(0), "", 1)
    # Words left over beyond the unit names ("plus cooling") mean we didn't understand it all.
    if re.search(r"\d", rest) or not total:
        return None
    return round(total)


def _minutes(recipe: dict, field: str) -> int | None:
    seconds = recipe.get(f"{field}_seconds")
    if isinstance(seconds, int | float) and not isinstance(seconds, bool) and seconds > 0:
        minutes = round(seconds / 60)
    else:
        minutes = _minutes_from_text(recipe.get(field))
    return minutes if minutes and 0 < minutes <= 10080 else None


def _positive(value: object) -> float:
    return float(value) if isinstance(value, int | float) and value > 0 else 0.0


def _yield(recipe: dict) -> tuple[str | None, int | None]:
    """The yield as text ("12 slices"), and the number of servings when Mealie has one."""
    servings = _positive(recipe.get("recipe_servings"))
    amount = _positive(recipe.get("recipe_yield_quantity"))
    label = _one_line(recipe.get("recipe_yield"))
    text = f"{_quantity(amount)} {label}" if amount and label else label if not amount else None
    return (text[:200] if text else None), (round(servings) if 1 <= servings <= 1000 else None)


def _description(recipe: dict, notes: list[dict]) -> str | None:
    # Tavola has no separate recipe notes yet, so they follow the description instead of being lost.
    paragraphs = [_text(recipe.get("description"))]
    for note in notes:
        title, text = _one_line(note.get("title")), _text(note.get("text"))
        if text:
            paragraphs.append(f"{title}: {text}" if title else text)
    return "\n\n".join(p for p in paragraphs if p) or None


def _created_at(recipe: dict) -> datetime | None:
    try:
        created = datetime.fromisoformat(recipe["created_at"])
    except (KeyError, TypeError, ValueError):
        return None
    return created if created.tzinfo else created.replace(tzinfo=UTC)


def _source_url(recipe: dict) -> str | None:
    url = _text(recipe.get("org_url"))
    return url if url and url.startswith(("http://", "https://")) and len(url) <= 2000 else None


def _by_recipe(database: dict, table: str) -> dict[object, list[dict]]:
    grouped: dict[object, list[dict]] = defaultdict(list)
    for row in database.get(table) or []:
        if isinstance(row, dict):
            grouped[row.get("recipe_id")].append(row)
    return grouped


def _by_id(database: dict, table: str) -> dict[object, dict]:
    return {row.get("id"): row for row in database.get(table) or [] if isinstance(row, dict)}


def _tag_names(database: dict) -> dict[object, list[str]]:
    """Each recipe's Mealie tags and categories, which Tavola treats alike."""
    names: dict[object, list[str]] = defaultdict(list)
    for table, links, column in (
        ("categories", "recipes_to_categories", "category_id"),
        ("tags", "recipes_to_tags", "tag_id"),
    ):
        labels = _by_id(database, table)
        for link in database.get(links) or []:
            if not isinstance(link, dict):
                continue
            name = _one_line((labels.get(link.get(column)) or {}).get("name"))
            if name and name[:50] not in names[link.get("recipe_id")]:
                names[link.get("recipe_id")].append(name[:50])
    return names


def _load_database(archive: zipfile.ZipFile) -> dict:
    try:
        info = archive.getinfo(DATABASE_FILE)
        if info.file_size > MAX_DATABASE_BYTES:
            raise NotABackup("The backup's database is too large")
        # Read in place: nothing from the archive is written to disk.
        with archive.open(info) as member:
            database = json.loads(member.read(MAX_DATABASE_BYTES + 1))
    except (zipfile.BadZipFile, KeyError, ValueError, OSError, EOFError) as error:
        raise NotABackup("Not a Mealie backup") from error
    if not isinstance(database, dict) or not isinstance(database.get("recipes"), list):
        raise NotABackup("Not a Mealie backup")
    return database


def _photo_loaders(archive: zipfile.ZipFile) -> dict[str, Callable[[], bytes | None]]:
    def loader(info: zipfile.ZipInfo) -> Callable[[], bytes | None]:
        def load() -> bytes | None:
            if info.file_size > MAX_PHOTO_BYTES:
                return None
            try:
                with archive.open(info) as member:
                    return member.read(MAX_PHOTO_BYTES + 1)
            except (zipfile.BadZipFile, OSError, EOFError, ValueError):
                return None

        return load

    loaders = {}
    for info in archive.infolist():
        if match := _PHOTO_MEMBER.fullmatch(info.filename):
            loaders[match.group(1)] = loader(info)
    return loaders


def read_backup(file: BinaryIO) -> Iterator[ForeignRecipe]:
    """Checks that the file is a backup, then returns its recipes one at a time."""
    try:
        archive = zipfile.ZipFile(file)
    except (zipfile.BadZipFile, OSError, ValueError) as error:
        raise NotABackup("Not a Mealie backup") from error
    try:
        database = _load_database(archive)
    except NotABackup:
        archive.close()
        raise
    return _recipes(archive, database)


def _recipes(archive: zipfile.ZipFile, database: dict) -> Iterator[ForeignRecipe]:
    with archive:
        units = _by_id(database, "ingredient_units")
        foods = _by_id(database, "ingredient_foods")
        ingredients = _by_recipe(database, "recipes_ingredients")
        steps = _by_recipe(database, "recipe_instructions")
        notes = _by_recipe(database, "notes")
        photos = _photo_loaders(archive)
        tags = _tag_names(database)

        for row in database["recipes"]:
            if not isinstance(row, dict) or not row.get("id"):
                continue
            recipe_id = row["id"]
            origin = f"mealie:{recipe_id}"[:100]
            title = _one_line(row.get("name")) or "Untitled recipe"
            recipe_yield, servings = _yield(row)
            try:
                recipe = RecipeIn(
                    title=title[:200],
                    description=_description(row, notes[recipe_id]),
                    source_url=_source_url(row),
                    recipe_yield=recipe_yield,
                    servings=servings,
                    prep_minutes=_minutes(row, "prep_time"),
                    cook_minutes=_minutes(row, "perform_time"),
                    total_minutes=_minutes(row, "total_time"),
                    ingredients=_lines(
                        ingredients[recipe_id], lambda r: _ingredient(r, units, foods)
                    ),
                    steps=_lines(steps[recipe_id], lambda r: _one_line(r.get("text"))),
                    tags=tags[recipe_id][:30],
                )
            except ValidationError as error:
                problem = error.errors()[0]["msg"]
                yield ForeignRecipe(origin=origin, title=title, recipe=None, problem=problem)
                continue
            yield ForeignRecipe(
                origin=origin,
                title=title,
                recipe=recipe,
                created_at=_created_at(row),
                load_photo=photos.get(str(recipe_id), lambda: None),
            )
