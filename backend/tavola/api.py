from fastapi import APIRouter
from pydantic import BaseModel

from tavola import __version__
from tavola.recipes import router as recipes

router = APIRouter()
router.include_router(recipes)


class Health(BaseModel):
    status: str
    version: str


@router.get("/health", response_model=Health, tags=["system"])
def health() -> Health:
    return Health(status="ok", version=__version__)
