from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from tavola import __version__
from tavola.api import router as api_v1
from tavola.config import Settings, get_settings
from tavola.db import create_db_engine, migrate
from tavola.security import AttemptLimiter

# index.html names the hashed asset files, so browsers must always revalidate it.
_NO_CACHE = {"Cache-Control": "no-cache"}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    engine = create_db_engine(settings.data_dir)
    migrate(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="Tavola",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.engine = engine
    app.state.data_dir = settings.data_dir
    app.state.sign_in_limiter = AttemptLimiter()
    app.include_router(api_v1, prefix="/api/v1")

    if settings.static_dir is not None:
        _serve_web_app(app, settings.static_dir.resolve())

    return app


def _serve_web_app(app: FastAPI, static_dir: Path) -> None:
    index = static_dir / "index.html"
    if not index.is_file():
        raise RuntimeError(f"TAVOLA_STATIC_DIR has no index.html: {static_dir}")

    assets = static_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        candidate = (static_dir / path).resolve()
        if path and candidate.is_relative_to(static_dir) and candidate.is_file():
            return FileResponse(candidate)
        # Any other path is a client-side route.
        return FileResponse(index, headers=_NO_CACHE)
