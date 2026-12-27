"""The web application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles

from . import __version__, background, keys
from .config import settings
from .database import migrate
from .errors import install_error_handlers
from .middleware import BodyLimit, ResponseHeaders
from .routers import accounts, admin, apps, downloads, github, security, tenants, uploads
from .services.deployments import recover


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    keys.derive("start")  # better a clear error now than at the first sign-in
    await run_in_threadpool(migrate)
    await run_in_threadpool(recover)
    background.start()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Cheesecake",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # Short names for the generated TypeScript client.
        generate_unique_id_function=lambda route: route.name,
    )
    install_error_handlers(app)
    app.add_middleware(BodyLimit)
    app.add_middleware(ResponseHeaders)
    # uploads and github come before apps, whose last route matches /api/apps/NAME/ANYTHING.
    for module in (accounts, security, tenants, admin, uploads, github, apps, downloads):
        app.include_router(module.router)
    if settings.web.is_dir():
        app.mount("/", StaticFiles(directory=settings.web, html=True), name="web")
    return app


app = create_app()
