"""Apps: names, access, creation and how they are shown."""

import json
import time
from typing import Any

from .. import schemas
from ..config import settings
from ..database import Connection, Row, database, value
from ..errors import ApiError, Forbidden, NotFound
from ..runtime import apps as registry
from ..security import DAY
from . import previews
from .containers import free_port, replace_container
from .docker import container, container_states
from .proxy import public_url
from .tenants import NAME, membership, must_be_active, record

RESERVED_ENDINGS = ("-prev", "-preview")
STATES = {
    "running": "running",
    "restarting": "crashing",
    "exited": "stopped",
    "created": "stopped",
    "dead": "stopped",
    "paused": "stopped",
}


def check_name(name: str) -> None:
    if name.endswith(RESERVED_ENDINGS):
        raise ApiError("Names ending in -prev or -preview are reserved for previews.")
    if settings.portal and name == settings.portal:
        raise ApiError(f"'{name}' is the dashboard's own address. Pick another name.")
    if not NAME.fullmatch(name):
        raise ApiError(
            "App names use 3-40 lowercase letters, digits and dashes, and start with a letter."
        )


def find(user: Row, name: str, need: str = "reader") -> Row:
    """The app, if this user may see it. Anything but reading also needs an active tenant."""
    with database() as db:
        app = db.execute("SELECT * FROM apps WHERE name=?", (name,)).fetchone()
    missing = NotFound(f"You have no app called '{name}'.")
    if not app:
        raise missing
    try:
        tenant = membership(user, app["tenant"], need)
    except NotFound:
        raise missing from None
    if need != "reader":
        must_be_active(tenant)
    return {**app, "role": tenant["role"]}


def create(db: Connection, user: str, tenant: Row, name: str) -> None:
    count = value(db, "SELECT count(*) FROM apps WHERE tenant=?", tenant["slug"])
    if count >= settings.tenant_max_apps:
        limit = settings.tenant_max_apps
        raise Forbidden(f"{tenant['name']} has reached its limit of {limit} apps.")
    db.execute(
        "INSERT INTO apps(name,owner,host_port,tenant) VALUES(?,?,?,?)",
        (name, user, free_port(db), tenant["slug"]),
    )


def env_of(app: Row) -> dict[str, str]:
    env: dict[str, str] = json.loads(app["env"])
    return env


def note(app: Row, user: str, text: str) -> None:
    with database() as db:
        record(db, app["tenant"], app["name"], user, text)


def redeploy(app: Row, version: int, env: dict[str, str], port: int | None = None) -> list[str]:
    """Run a version that is already built. Returns warnings."""
    with database() as db:
        inner = value(db, "SELECT inner_port FROM deployments WHERE id=?", version)
    notes: list[str] = []
    replace_container(app["name"], version, port or inner, env, app["host_port"], notes.append)
    return notes


# ---- views


def version_view(row: Row, current: int | None) -> schemas.Version:
    status = "live" if row["id"] == current else row["status"]
    return schemas.Version.model_validate({**row, "status": status})


def views(rows: list[Row]) -> list[schemas.App]:
    states = container_states()
    with database() as db:
        return [_view(db, row, states) for row in rows]


def _view(db: Connection, app: Row, states: dict[str, str]) -> schemas.App:
    name, current = app["name"], app["current"]
    recent = db.execute(
        "SELECT id, status FROM deployments WHERE app=? ORDER BY id DESC LIMIT 8", (name,)
    ).fetchall()
    live: dict[str, Any] = (
        db.execute(
            "SELECT user, created, inner_port, note FROM deployments WHERE id=?", (current,)
        ).fetchone()
        or {}
    )
    source = db.execute("SELECT * FROM links WHERE app=?", (name,)).fetchone()
    since = int(time.time()) - DAY
    uptime = value(db, "SELECT avg(up) FROM samples WHERE app=? AND at>?", name, since)

    status = STATES.get(states.get(container(name), ""), "not deployed")
    progress = registry.progress.get(name)
    if registry.is_queued(name) or (recent and recent[0]["status"] == "building"):
        status = "deploying"
    elif registry.is_busy(name):
        status = "updating"
    return schemas.App(
        name=name,
        tenant=app["tenant"],
        owner=app["owner"],
        port=app["host_port"],
        url=public_url(name, app["public"]),
        public=app["public"],
        status=status,
        deployment=current,
        inner_port=live.get("inner_port"),
        note=live.get("note", ""),
        by=live.get("user"),
        at=live.get("created"),
        uptime=uptime,
        recent=[
            schemas.RecentVersion(id=r["id"], status="live" if r["id"] == current else r["status"])
            for r in reversed(recent)
        ],
        preview=previews.view(app),
        source=schemas.Source.model_validate(source) if source else None,
        baking=schemas.Baking(id=progress.id, stage=progress.stage, progress=progress.fraction)
        if progress
        else None,
    )
