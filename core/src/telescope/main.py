from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.exceptions import HTTPException

from telescope import http_errors as errors
from telescope.config import limits_from_env
from telescope.db.engine import database_url, make_engine, migrate
from telescope.features.annotations import api as annotations
from telescope.features.classes import api as classes
from telescope.features.images import api as images
from telescope.features.projects import api as projects
from telescope.hosts import AllowedHosts, SameOrigin

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    url = database_url()
    migrate(url)
    app.state.engine = make_engine(url)
    app.state.upload_limits = limits_from_env()
    yield
    app.state.engine.dispose()


app = FastAPI(title="Telescope", lifespan=lifespan)
errors.install(app)
app.add_middleware(SameOrigin)  # runs after the host check
app.add_middleware(AllowedHosts)
app.include_router(projects.router)
app.include_router(classes.router)
app.include_router(images.router)
app.include_router(annotations.router)


@app.get("/api/health", response_class=PlainTextResponse)
def health() -> str:
    return "ok"


@app.exception_handler(HTTPException)
async def web_app(request: Request, exc: HTTPException) -> Response:
    """Serve the web app for unmatched GET paths; unknown `/api` paths get `not_found`."""
    path = request.url.path
    index = STATIC / "index.html"
    if exc.status_code != 404 or request.method not in ("GET", "HEAD"):
        return await http_exception_handler(request, exc)
    if path == "/api" or path.startswith("/api/"):
        return JSONResponse(errors.body("not_found", "Not found."), status_code=404)
    if not index.is_file():
        return await http_exception_handler(request, exc)
    file = (STATIC / path.lstrip("/")).resolve()
    if file.is_file() and file.is_relative_to(STATIC.resolve()):
        return FileResponse(file)
    return FileResponse(index)
