"""Keeps each recipe's photo on disk, in the data directory beside the database.

Three files per recipe: the picture exactly as it arrived, a full version sized for screens,
and a small 4:3 crop for the cookbook's cards.
"""

import io
import secrets
import shutil
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 20 * 1024 * 1024
# Larger than any phone camera; a bound on the memory a crafted file can make us use.
MAX_PIXELS = 60_000_000
FULL_EDGE = 1600
CARD_SIZE = (800, 600)

_EXTENSIONS = {"JPEG": "jpg", "MPO": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}
MEDIA_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}

Size = Literal["card", "full", "original"]


class BadPhoto(Exception):
    """The file isn't a picture we can use."""


def _folder(data_dir: Path, recipe_id: str) -> Path:
    return data_dir / "photos" / recipe_id


def save_photo(data_dir: Path, recipe_id: str, data: bytes) -> str:
    """Stores a recipe's photo, replacing any it had. Returns the new photo version."""
    if len(data) > MAX_BYTES:
        raise BadPhoto("The photo is too large")
    try:
        image = Image.open(io.BytesIO(data))
        extension = _EXTENSIONS.get(image.format or "")
        if extension is None:
            raise BadPhoto("Use a JPEG, PNG, WebP or GIF picture")
        # The size comes from the file's header, so this is checked before any decoding.
        if image.width * image.height > MAX_PIXELS:
            raise BadPhoto("The photo is too large")
        # Phones store a sideways picture plus a note saying which way is up. Apply the note.
        upright = ImageOps.exif_transpose(image)
        upright = upright.convert("RGBA" if "A" in upright.getbands() else "RGB")
        full = upright.copy()
        full.thumbnail((FULL_EDGE, FULL_EDGE))
        card = ImageOps.fit(upright, CARD_SIZE)
    except BadPhoto:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise BadPhoto("The file is not a picture we can read") from None

    folder = _folder(data_dir, recipe_id)
    incoming = folder.with_name(f"{recipe_id}.incoming")
    shutil.rmtree(incoming, ignore_errors=True)
    incoming.mkdir(parents=True)
    (incoming / f"original.{extension}").write_bytes(data)
    full.save(incoming / "full.webp", "WEBP", quality=82)
    card.save(incoming / "card.webp", "WEBP", quality=80)
    # Swapped in only once complete, so a failure part-way never leaves half a photo.
    shutil.rmtree(folder, ignore_errors=True)
    incoming.rename(folder)
    return secrets.token_hex(4)


def delete_photo(data_dir: Path, recipe_id: str) -> None:
    shutil.rmtree(_folder(data_dir, recipe_id), ignore_errors=True)


def photo_file(data_dir: Path, recipe_id: str, size: Size) -> Path | None:
    folder = _folder(data_dir, recipe_id)
    if size == "original":
        return next(iter(sorted(folder.glob("original.*"))), None)
    path = folder / f"{size}.webp"
    return path if path.is_file() else None
