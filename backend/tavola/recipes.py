from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import and_, delete, exists, func, select
from sqlalchemy.orm import Session

from tavola import fetching, photos
from tavola.db import get_session, utcnow
from tavola.fetching import FetchError
from tavola.models import Ingredient, Recipe, Step, Tag, recipe_tags
from tavola.schemas import RecipeIn, RecipeOut, RecipePage, RecipeSummary
from tavola.search import fold, search_text, terms
from tavola.sources import source_key

router = APIRouter(prefix="/recipes", tags=["recipes"])

DbSession = Annotated[Session, Depends(get_session)]


def _load(session: Session, recipe_id: UUID) -> Recipe:
    recipe = session.get(Recipe, str(recipe_id))
    if recipe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recipe not found")
    return recipe


def _tags(session: Session, names: list[str]) -> list[Tag]:
    """The tags with these names, creating any that don't exist yet."""
    wanted: dict[str, str] = {}
    for name in names:
        wanted.setdefault(fold(name), name)
    wanted.pop("", None)
    if not wanted:
        return []
    # Tags just made for another recipe in this session may not have reached the database yet.
    session.flush()
    found = {tag.key: tag for tag in session.scalars(select(Tag).where(Tag.key.in_(wanted)))}
    for key, name in wanted.items():
        if key not in found:
            found[key] = Tag(name=name, key=key)
            session.add(found[key])
    return list(found.values())


def _refresh_search(recipe: Recipe) -> None:
    recipe.search_title = fold(recipe.title)
    recipe.search_text = search_text(
        title=recipe.title,
        description=recipe.description,
        author=recipe.author,
        source_url=recipe.source_url,
        ingredients=[line.text for line in recipe.ingredients],
        tags=[tag.name for tag in recipe.tags],
    )


def set_tags(session: Session, recipe: Recipe, names: list[str]) -> None:
    recipe.tags = _tags(session, names)
    _refresh_search(recipe)


def drop_unused_tags(session: Session) -> None:
    session.execute(delete(Tag).where(~exists().where(recipe_tags.c.tag_id == Tag.id)))


def apply_draft(session: Session, recipe: Recipe, data: RecipeIn) -> None:
    fields = data.model_dump(exclude={"ingredients", "steps", "photo_url", "tags"})
    for field, value in fields.items():
        setattr(recipe, field, value)
    recipe.source_key = source_key(data.source_url)
    # Order is the order the lines arrive in.
    recipe.ingredients = [
        Ingredient(position=i, section=line.section, text=line.text)
        for i, line in enumerate(data.ingredients)
    ]
    recipe.steps = [
        Step(position=i, section=line.section, text=line.text) for i, line in enumerate(data.steps)
    ]
    set_tags(session, recipe, data.tags)


def _data_dir(request: Request) -> Path:
    return request.app.state.data_dir


DataDir = Annotated[Path, Depends(_data_dir)]


def set_photo(data_dir: Path, recipe: Recipe, data: bytes) -> None:
    """Stores the picture and points the recipe at it. Raises BadPhoto if it isn't usable."""
    recipe.photo_version = photos.save_photo(data_dir, recipe.id, data)


def _fetch_photo(data_dir: Path, recipe: Recipe, url: str | None) -> None:
    """Downloads the photo a draft points at. The recipe is worth saving even if this fails."""
    if not url:
        return
    try:
        set_photo(data_dir, recipe, fetching.fetch_image(url))
    except (FetchError, photos.BadPhoto):
        pass


@router.get("", response_model=RecipePage)
def list_recipes(
    session: DbSession,
    q: Annotated[str | None, Query(max_length=200)] = None,
    tag: Annotated[list[str] | None, Query(max_length=30)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RecipePage:
    """Recipes, newest first.

    `q` searches titles, descriptions, authors, source sites, ingredients and tags; a recipe
    must contain every word, ignoring case and accents, and those with the words in the title
    come first. `tag` may be repeated; a recipe must carry every tag given.
    """
    words = terms(q)
    matching = select(Recipe)
    for word in words:
        matching = matching.where(Recipe.search_text.contains(word, autoescape=True))
    for name in tag or []:
        matching = matching.where(Recipe.tags.any(Tag.key == fold(name)))

    total = session.scalar(select(func.count()).select_from(matching.subquery())) or 0
    order = [Recipe.created_at.desc(), Recipe.id]
    if words:
        in_title = and_(*(Recipe.search_title.contains(w, autoescape=True) for w in words))
        order.insert(0, in_title.desc())
    recipes = session.scalars(matching.order_by(*order).limit(limit).offset(offset)).all()
    return RecipePage(items=[RecipeSummary.model_validate(r) for r in recipes], total=total)


@router.post("", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
def create_recipe(
    data: RecipeIn, session: DbSession, data_dir: DataDir, response: Response
) -> Recipe:
    now = utcnow()
    recipe = Recipe(created_at=now, updated_at=now)
    apply_draft(session, recipe, data)
    session.add(recipe)
    # Saved first: the photo is filed under the recipe's ID, and must not hold the recipe up.
    session.commit()
    _fetch_photo(data_dir, recipe, data.photo_url)
    session.commit()
    response.headers["Location"] = f"/api/v1/recipes/{recipe.id}"
    return recipe


@router.get("/{recipe_id}", response_model=RecipeOut)
def get_recipe(recipe_id: UUID, session: DbSession) -> Recipe:
    return _load(session, recipe_id)


@router.put("/{recipe_id}", response_model=RecipeOut)
def replace_recipe(
    recipe_id: UUID, data: RecipeIn, session: DbSession, data_dir: DataDir
) -> Recipe:
    recipe = _load(session, recipe_id)
    apply_draft(session, recipe, data)
    # Set by hand so that editing only an ingredient or step still counts as a change.
    recipe.updated_at = utcnow()
    session.flush()
    drop_unused_tags(session)
    session.commit()
    _fetch_photo(data_dir, recipe, data.photo_url)
    session.commit()
    return recipe


@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe(recipe_id: UUID, session: DbSession, data_dir: DataDir) -> None:
    recipe = _load(session, recipe_id)
    session.delete(recipe)
    session.flush()
    drop_unused_tags(session)
    session.commit()
    photos.delete_photo(data_dir, recipe.id)


@router.put("/{recipe_id}/photo", response_model=RecipeOut)
def upload_photo(
    recipe_id: UUID, file: UploadFile, session: DbSession, data_dir: DataDir
) -> Recipe:
    """Set or replace the recipe's photo with an uploaded JPEG, PNG, WebP or GIF."""
    recipe = _load(session, recipe_id)
    if file.size is not None and file.size > photos.MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The photo is too large")
    try:
        set_photo(data_dir, recipe, file.file.read(photos.MAX_BYTES + 1))
    except photos.BadPhoto as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    recipe.updated_at = utcnow()
    session.commit()
    return recipe


@router.delete("/{recipe_id}/photo", response_model=RecipeOut)
def remove_photo(recipe_id: UUID, session: DbSession, data_dir: DataDir) -> Recipe:
    recipe = _load(session, recipe_id)
    if recipe.photo_version:
        recipe.photo_version = None
        recipe.updated_at = utcnow()
        session.commit()
        photos.delete_photo(data_dir, recipe.id)
    return recipe


@router.get("/{recipe_id}/photo/{size}", response_class=FileResponse)
def get_photo(
    recipe_id: UUID, size: photos.Size, session: DbSession, data_dir: DataDir
) -> FileResponse:
    """The recipe's photo: "card" (4:3 crop), "full" (whole picture) or "original" (as received)."""
    recipe = _load(session, recipe_id)
    path = photos.photo_file(data_dir, recipe.id, size) if recipe.photo_version else None
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This recipe has no photo")
    return FileResponse(
        path,
        media_type=photos.MEDIA_TYPES.get(path.suffix.lstrip("."), "application/octet-stream"),
        # The address changes whenever the photo does, so a device can keep its copy for good.
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )
