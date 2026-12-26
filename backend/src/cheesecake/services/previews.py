"""Previews: any kept version, running next to the live one for a while at its own address.

A preview gets the app's settings but an empty, temporary /data, so it cannot change saved data.
"""

import time

from .. import schemas
from ..database import Row, database, value
from ..errors import ApiError, Conflict
from ..runtime import state_lock
from . import apps as app_service
from .containers import Emit, free_port, run_container, silent_warning
from .docker import container, docker
from .proxy import public_url, sync_proxy

LIFETIME = 3600


def _name(app: str) -> str:
    return f"{app}-preview"


def close(app: str) -> bool:
    with database() as db:
        found = db.execute("DELETE FROM previews WHERE app=?", (app,)).rowcount > 0
    if found:
        docker("rm", "-f", container(_name(app)))
        sync_proxy()
    return found


def view(app: Row) -> schemas.Preview | None:
    with database() as db:
        row = db.execute(
            "SELECT * FROM previews WHERE app=? AND ready=1", (app["name"],)
        ).fetchone()
    if not row:
        return None
    url = public_url(_name(app["name"]), app["public"])
    return schemas.Preview(
        id=row["dep"], port=row["host_port"], expires=row["expires"], by=row["user"], url=url
    )


def start(app: Row, version: int, inner_port: int, user: str, emit: Emit) -> schemas.Preview:
    name = app["name"]
    close(name)
    with state_lock, database() as db:
        if value(db, "SELECT 1 FROM apps WHERE name=?", _name(name)):
            raise Conflict(f"An app called {_name(name)} already uses the preview address.")
        port = free_port(db)
        db.execute(
            "INSERT INTO previews(app,dep,host_port,expires,user) VALUES(?,?,?,?,?)",
            (name, version, port, int(time.time()) + LIFETIME, user),
        )
    docker("rm", "-f", container(_name(name)))
    problem, answered = run_container(
        container(_name(name)), name, version, inner_port, app_service.env_of(app), port,
        "--restart", "no", "--tmpfs", "/data:mode=1777,size=64m",
    )  # fmt: skip
    if problem:
        close(name)
        raise ApiError(problem)
    if not answered:
        emit(silent_warning(inner_port))
    if warning := sync_proxy():
        emit(f"Warning: {warning}")
    with database() as db:
        db.execute("UPDATE previews SET ready=1 WHERE app=?", (name,))
    shown = view(app)
    if not shown:
        raise ApiError("The preview was closed again.")
    return shown


def close_expired() -> None:
    from ..runtime import apps

    with database() as db:
        rows = db.execute(
            "SELECT app FROM previews WHERE expires<?", (int(time.time()),)
        ).fetchall()
    for row in rows:
        with apps.lock(row["app"]):
            close(row["app"])
