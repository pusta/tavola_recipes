"""Finding recipes by what they are called and what goes into them."""

import unicodedata
from urllib.parse import urlsplit

MAX_TERMS = 8


def fold(text: str) -> str:
    """Reduces text to a form where "Ragù", "ragu" and "RAGU" are the same.

    Lowercases, drops accents and collapses whitespace.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def terms(query: str | None) -> list[str]:
    """The words of a search. A recipe matches when it contains every one of them."""
    return fold(query or "").split()[:MAX_TERMS]


def _site(url: str | None) -> str:
    try:
        return (urlsplit(url or "").hostname or "").removeprefix("www.")
    except ValueError:
        return ""


def search_text(
    *,
    title: str,
    description: str | None,
    author: str | None,
    source_url: str | None,
    ingredients: list[str],
    tags: list[str],
) -> str:
    """Everything a search looks through, folded. Steps are left out: they mention
    too many things in passing, so a search for "salt" would return the whole cookbook."""
    parts = [title, description or "", author or "", _site(source_url), *ingredients, *tags]
    return fold("\n".join(part for part in parts if part))
