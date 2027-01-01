from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tavola.db import get_session
from tavola.models import Tag, recipe_tags
from tavola.schemas import TagCount

router = APIRouter(prefix="/tags", tags=["tags"])


@router.get("", response_model=list[TagCount])
def list_tags(session: Annotated[Session, Depends(get_session)]) -> list[TagCount]:
    """Every tag in use, in alphabetical order, with how many recipes carry it."""
    rows = session.execute(
        select(Tag.name, func.count(recipe_tags.c.recipe_id))
        .join(recipe_tags, recipe_tags.c.tag_id == Tag.id)
        .group_by(Tag.id)
        .order_by(Tag.key)
    )
    return [TagCount(name=name, recipes=count) for name, count in rows]
