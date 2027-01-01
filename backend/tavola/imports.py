from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from tavola import fetching, mealie
from tavola.db import get_session, utcnow
from tavola.fetching import FetchError
from tavola.importing import ImportedRecipe, NotARecipe, read_recipe
from tavola.models import Recipe
from tavola.recipes import apply_draft
from tavola.schemas import OptionalUrl
from tavola.sources import source_key

router = APIRouter(prefix="/imports", tags=["imports"])


class ImportRequest(BaseModel):
    url: OptionalUrl


class ImportProblem(BaseModel):
    # "duplicate": already saved, see recipe_id. "unreachable": the page couldn't be downloaded.
    # "not_a_recipe": the page downloaded, but no recipe could be read from it.
    code: str
    recipe_id: str | None = None


def _problem(status_code: int, code: str, recipe_id: str | None = None) -> JSONResponse:
    body = ImportProblem(code=code, recipe_id=recipe_id)
    return JSONResponse(body.model_dump(), status_code=status_code)


def _saved_recipe_id(db: Session, url: str) -> str | None:
    key = source_key(url)
    if key is None:
        return None
    return db.scalar(select(Recipe.id).where(Recipe.source_key == key).limit(1))


@router.post(
    "",
    response_model=ImportedRecipe,
    responses={
        status.HTTP_409_CONFLICT: {"model": ImportProblem},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ImportProblem},
        status.HTTP_502_BAD_GATEWAY: {"model": ImportProblem},
    },
)
def import_from_link(
    data: ImportRequest, db: Annotated[Session, Depends(get_session)]
) -> ImportedRecipe | JSONResponse:
    """Read a recipe from a web page and return it as a draft. Nothing is saved:
    the cook reviews the draft and saves it like any recipe they wrote."""
    if data.url is None:
        return _problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "not_a_recipe")
    if saved := _saved_recipe_id(db, data.url):
        return _problem(status.HTTP_409_CONFLICT, "duplicate", saved)
    try:
        final_url, html = fetching.fetch_html(data.url)
    except FetchError:
        return _problem(status.HTTP_502_BAD_GATEWAY, "unreachable")
    try:
        imported = read_recipe(html, final_url)
    except NotARecipe:
        return _problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "not_a_recipe")
    # The pasted link may have been a redirect or a variant of one already saved.
    if saved := _saved_recipe_id(db, imported.recipe.source_url or final_url):
        return _problem(status.HTTP_409_CONFLICT, "duplicate", saved)
    return imported


class SkippedRecipe(BaseModel):
    title: str
    reason: str


class CookbookImport(BaseModel):
    imported: int
    # Recipes left alone because the cookbook already has them.
    already_saved: int
    # Recipes that couldn't be converted.
    failed: list[SkippedRecipe]


@router.post("/mealie", response_model=CookbookImport)
def import_mealie_backup(
    file: UploadFile, db: Annotated[Session, Depends(get_session)]
) -> CookbookImport:
    """Add the recipes from a Mealie backup (.zip) to the cookbook.

    Recipes imported from the same backup before, or whose link is already saved, are skipped,
    so it is safe to upload a backup more than once.
    """
    try:
        found = list(mealie.read_backup(file.file))
    except mealie.NotABackup:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "This file is not a Mealie backup"
        ) from None

    known_origins = set(db.scalars(select(Recipe.origin).where(Recipe.origin.is_not(None))))
    # Links saved before this import. Two recipes within the backup may share a link:
    # the cook kept both in Mealie, so both are brought over.
    known_links = set(db.scalars(select(Recipe.source_key).where(Recipe.source_key.is_not(None))))

    result = CookbookImport(imported=0, already_saved=0, failed=[])
    now = utcnow()
    for item in found:
        if item.recipe is None:
            reason = item.problem or "Could not be read"
            result.failed.append(SkippedRecipe(title=item.title, reason=reason))
            continue
        if item.origin in known_origins or source_key(item.recipe.source_url) in known_links:
            result.already_saved += 1
            continue
        known_origins.add(item.origin)
        # Keeps the date the recipe was first added, so the cookbook stays in its familiar order.
        recipe = Recipe(origin=item.origin, created_at=item.created_at or now, updated_at=now)
        apply_draft(recipe, item.recipe)
        db.add(recipe)
        result.imported += 1
    db.commit()
    return result
