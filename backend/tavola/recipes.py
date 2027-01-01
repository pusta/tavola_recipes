from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tavola.db import get_session, utcnow
from tavola.models import Ingredient, Recipe, Step
from tavola.schemas import RecipeIn, RecipeOut, RecipePage, RecipeSummary
from tavola.sources import source_key

router = APIRouter(prefix="/recipes", tags=["recipes"])

DbSession = Annotated[Session, Depends(get_session)]


def _load(session: Session, recipe_id: UUID) -> Recipe:
    recipe = session.get(Recipe, str(recipe_id))
    if recipe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recipe not found")
    return recipe


def apply_draft(recipe: Recipe, data: RecipeIn) -> None:
    for field, value in data.model_dump(exclude={"ingredients", "steps"}).items():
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


@router.get("", response_model=RecipePage)
def list_recipes(
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RecipePage:
    """Recipes, newest first."""
    total = session.scalar(select(func.count()).select_from(Recipe)) or 0
    recipes = session.scalars(
        select(Recipe).order_by(Recipe.created_at.desc(), Recipe.id).limit(limit).offset(offset)
    ).all()
    return RecipePage(items=[RecipeSummary.model_validate(r) for r in recipes], total=total)


@router.post("", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
def create_recipe(data: RecipeIn, session: DbSession, response: Response) -> Recipe:
    now = utcnow()
    recipe = Recipe(created_at=now, updated_at=now)
    apply_draft(recipe, data)
    session.add(recipe)
    session.commit()
    response.headers["Location"] = f"/api/v1/recipes/{recipe.id}"
    return recipe


@router.get("/{recipe_id}", response_model=RecipeOut)
def get_recipe(recipe_id: UUID, session: DbSession) -> Recipe:
    return _load(session, recipe_id)


@router.put("/{recipe_id}", response_model=RecipeOut)
def replace_recipe(recipe_id: UUID, data: RecipeIn, session: DbSession) -> Recipe:
    recipe = _load(session, recipe_id)
    apply_draft(recipe, data)
    # Set by hand so that editing only an ingredient or step still counts as a change.
    recipe.updated_at = utcnow()
    session.commit()
    return recipe


@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe(recipe_id: UUID, session: DbSession) -> None:
    session.delete(_load(session, recipe_id))
    session.commit()
