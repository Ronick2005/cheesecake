"""Deploying a folder: ch and the dashboard send it as one compressed file."""

import os
import tempfile
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from starlette.requests import ClientDisconnect

from ..config import MEGABYTE, settings
from ..database import Row, database, value
from ..dependencies import CurrentUser, TenantAccess, UploadLimit
from ..errors import ApiError, Conflict, NotFound, TooLarge
from ..runtime import apps as registry
from ..runtime import state_lock
from ..services import apps as service
from ..services import previews
from ..services.containers import Emit
from ..services.deployments import deploy
from ..services.proxy import public_url, sync_proxy
from ..streaming import stream_work

router = APIRouter(prefix="/api", tags=["apps"])

SOURCES = ("terminal", "github", "browser")
FIRST_DEPLOY = "Deploy the app once before you preview a new version."


def _app_exists(name: str) -> bool:
    with database() as db:
        return bool(value(db, "SELECT 1 FROM apps WHERE name=?", name))


def _allow(user: Row, name: str, tenant: str) -> Row | None:
    """May this user deploy here? Returns the tenant a new app would go to, None if it exists."""
    if not _app_exists(name):
        return TenantAccess("contributor")(user, tenant)
    try:
        service.find(user, name, "contributor")
    except NotFound:
        message = f"The name '{name}' is taken. Pick another with --name."
        raise Conflict(message) from None
    return None


def _claim(user: Row, name: str, tenant: Row | None, preview: bool) -> None:
    """Create the app if it is new."""
    with state_lock, database() as db:
        if value(db, "SELECT 1 FROM apps WHERE name=?", name):
            return
        if not tenant:
            raise Conflict("The app was just deleted. Try again.")
        if preview:
            raise ApiError(FIRST_DEPLOY)
        service.create(db, user["name"], tenant, name)


async def _save(request: Request, limit: int) -> Path:
    handle, path = tempfile.mkstemp(dir=settings.data)
    size = 0
    try:
        with os.fdopen(handle, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise TooLarge(f"Upload is over the {limit // MEGABYTE} MB limit.")
                await run_in_threadpool(f.write, chunk)
    except BaseException as e:
        Path(path).unlink()
        if isinstance(e, ClientDisconnect):
            raise ApiError("The upload was cut short.") from None
        raise
    return Path(path)


@router.post("/apps/{name}/deploy")
async def deploy_upload(
    request: Request,
    name: str,
    user: CurrentUser,
    limit: UploadLimit,
    port: Annotated[int | None, Query(ge=1, le=65535)] = None,
    note: str = "",
    source: str = "",
    preview: bool = False,
    ping: bool = False,
) -> StreamingResponse:
    """The body is a tar.gz or zip. The answer is one JSON object per line, ending in a result."""
    service.check_name(name)
    length = request.headers.get("content-length", "0")
    if length.isdigit() and int(length) > limit:
        raise TooLarge(f"Upload is over the {limit // MEGABYTE} MB limit.")
    try:
        tenant = await run_in_threadpool(_allow, user, name, request.headers.get("x-tenant", ""))
    except ApiError:
        async for _ in request.stream():  # read and throw away, so the refusal gets through
            pass
        raise
    archive = await _save(request, limit)

    def work(emit: Emit) -> dict[str, Any]:
        with registry.exclusive(name):
            app = service.find(user, name, "contributor")
            if preview and not app["current"]:
                raise ApiError(FIRST_DEPLOY)
            version = deploy(
                app,
                user["name"],
                archive=archive,
                port=port,
                note=" ".join(note.split())[:200],
                source=source if source in SOURCES else "",
                preview=preview,
                listener=emit,
            )
        if preview:
            shown = previews.view(app)
            if not shown:
                raise ApiError("The preview was closed again.")
            return {"deployment": version, "port": shown.port, "url": shown.url, "preview": True}
        if not app["current"] and (problem := sync_proxy()):
            emit(f"Warning: {problem}")
        url = public_url(name, app["public"])
        return {"deployment": version, "port": app["host_port"], "url": url}

    try:
        await run_in_threadpool(_allow, user, name, request.headers.get("x-tenant", ""))
        await run_in_threadpool(_claim, user, name, tenant, preview)
        return stream_work(work, ping, finished=archive.unlink)
    except BaseException:
        archive.unlink()
        raise
