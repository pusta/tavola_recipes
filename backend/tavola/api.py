from fastapi import APIRouter, Depends
from pydantic import BaseModel

from tavola import __version__, auth
from tavola.imports import router as imports
from tavola.recipes import router as recipes
from tavola.tags import router as tags

router = APIRouter()

# Open to everyone: what's needed to check the server, set it up and sign in.
router.include_router(auth.public)

# Everything else needs a signed-in household member.
_signed_in = APIRouter(dependencies=[Depends(auth.current_user)])
_signed_in.include_router(auth.private)
_signed_in.include_router(recipes)
_signed_in.include_router(imports)
_signed_in.include_router(tags)
router.include_router(_signed_in)


class Health(BaseModel):
    status: str
    version: str


@router.get("/health", response_model=Health, tags=["system"])
def health() -> Health:
    return Health(status="ok", version=__version__)
