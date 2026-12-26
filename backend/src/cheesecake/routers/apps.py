"""Apps: status, settings, versions, previews, logs and health."""

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from .. import schemas
from ..config import settings
from ..database import database, value
from ..dependencies import CurrentUser, ReadableTenant
from ..errors import ApiError, NotFound
from ..runtime import apps as registry
from ..services import apps as service
from ..services import github, health, previews
from ..services.builds import read_fingerprint
from ..services.deployments import KEEP_LOG
from ..services.docker import container, docker, image, volume
from ..services.proxy import public_url, sync_proxy
from ..streaming import stream_command

router = APIRouter(prefix="/api", tags=["apps"])

ACTIONS = {"start": "Started", "stop": "Stopped", "restart": "Restarted"}
MAX_FILES_SHOWN = 100


@router.get("/apps")
def list_apps(tenant: ReadableTenant) -> list[schemas.App]:
    with database() as db:
        rows = db.execute(
            "SELECT * FROM apps WHERE tenant=? ORDER BY name", (tenant["slug"],)
        ).fetchall()
    return service.views(rows)


@router.get("/apps/{name}")
def get_app(name: str, user: CurrentUser) -> schemas.AppDetail:
    app = service.find(user, name)
    return schemas.AppDetail(**dict(service.views([app])[0]), role=app["role"])


@router.delete("/apps/{name}")
def delete_app(name: str, user: CurrentUser) -> schemas.Ok:
    app = service.find(user, name, "contributor")
    with registry.exclusive(name):
        previews.close(name)
        docker("rm", "-f", container(name))
        docker("volume", "rm", volume(name))
        with database() as db:
            kept = db.execute(
                "SELECT id FROM deployments WHERE app=? AND status='ok'", (name,)
            ).fetchall()
            db.execute(
                "DELETE FROM manifests WHERE dep IN (SELECT id FROM deployments WHERE app=?)",
                (name,),
            )
            db.execute("DELETE FROM samples WHERE app=?", (name,))
            db.execute("DELETE FROM deployments WHERE app=?", (name,))
            github.drop_link(db, app)
            db.execute("DELETE FROM apps WHERE name=?", (name,))
        for row in kept:
            docker("rmi", image(name, row["id"]))
    sync_proxy()
    service.note(app, user["name"], "Deleted the app and its data")
    return schemas.Ok()


@router.get("/apps/{name}/stats")
def stats(name: str, user: CurrentUser) -> schemas.Stats:
    service.find(user, name)
    form = "{{.CPUPerc}}|{{.MemUsage}}"
    result = docker("stats", "--no-stream", "--format", form, container(name))
    cpu, _, memory = result.stdout.strip().partition("|")
    if result.returncode or not memory:
        return schemas.Stats()
    return schemas.Stats(cpu=cpu, memory=memory)


@router.get("/apps/{name}/health")
def get_health(
    name: str, user: CurrentUser, period: Annotated[str, Query(alias="range")] = "day"
) -> schemas.Health:
    service.find(user, name)
    return health.history(name, week=period == "week")


@router.get("/apps/{name}/logs")
def logs(
    name: str,
    user: CurrentUser,
    tail: Annotated[int, Query(ge=0)] = 100,
    follow: bool = False,
    ping: bool = False,
) -> StreamingResponse:
    service.find(user, name)
    follow_option = ["-f"] if follow else []
    command = ["docker", "logs", "--tail", str(tail), *follow_option, container(name)]
    return stream_command(command, ping)


# ---- settings


@router.get("/apps/{name}/env")
def get_env(name: str, user: CurrentUser) -> dict[str, str | None]:
    """Settings often hold passwords, so readers only see the names."""
    app = service.find(user, name)
    return {k: None if app["role"] == "reader" else v for k, v in service.env_of(app).items()}


@router.post("/apps/{name}/env")
def set_env(name: str, body: schemas.EnvChange, user: CurrentUser) -> schemas.Changed:
    service.find(user, name, "contributor")
    with registry.exclusive(name):
        app = service.find(user, name, "contributor")
        merged = {**service.env_of(app), **body.set}
        env = {k: v for k, v in merged.items() if k not in body.unset}
        notes = service.redeploy(app, app["current"], env) if app["current"] else []
        with database() as db:
            db.execute("UPDATE apps SET env=? WHERE name=?", (json.dumps(env), name))
    changed = ", ".join([*body.set, *body.unset])
    service.note(app, user["name"], f"Changed settings: {changed}")
    return schemas.Changed(notes=notes)


@router.post("/apps/{name}/port")
def set_port(name: str, body: schemas.PortChange, user: CurrentUser) -> schemas.Changed:
    service.find(user, name, "contributor")
    with registry.exclusive(name):
        app = service.find(user, name, "contributor")
        if not app["current"]:
            raise ApiError("Deploy the app first.")
        notes = service.redeploy(app, app["current"], service.env_of(app), body.port)
        with database() as db:
            db.execute(
                "UPDATE deployments SET inner_port=? WHERE id=?", (body.port, app["current"])
            )
            db.execute("UPDATE links SET port=? WHERE app=?", (body.port, name))
    service.note(app, user["name"], f"Changed the container port to {body.port}")
    return schemas.Changed(notes=notes)


@router.post("/apps/{name}/public")
def set_public(name: str, body: schemas.PublicChange, user: CurrentUser) -> schemas.PublicUrl:
    if not settings.domain:
        raise ApiError("This server has no domain, so apps have no public address.")
    app = service.find(user, name, "contributor")
    with database() as db:
        db.execute("UPDATE apps SET public=? WHERE name=?", (body.public, name))
    if problem := sync_proxy():
        raise ApiError(problem, 500)
    service.note(app, user["name"], f"Turned the public address {'on' if body.public else 'off'}")
    return schemas.PublicUrl(url=public_url(name, body.public))


@router.get("/apps/{name}/dockerfile")
def get_dockerfile(name: str, user: CurrentUser) -> schemas.DockerfileView:
    app = service.find(user, name)
    return schemas.DockerfileView(custom=app["dockerfile"], used=app["built_with"])


@router.post("/apps/{name}/dockerfile")
def set_dockerfile(name: str, body: schemas.DockerfileChange, user: CurrentUser) -> schemas.Ok:
    app = service.find(user, name, "contributor")
    with database() as db:
        db.execute("UPDATE apps SET dockerfile=? WHERE name=?", (body.text, name))
    own = "Went back to the project's own Dockerfile"
    service.note(app, user["name"], "Changed the Dockerfile" if body.text else own)
    return schemas.Ok()


# ---- versions


@router.get("/deployments")
def list_deployments(tenant: ReadableTenant) -> list[schemas.Version]:
    with database() as db:
        rows = db.execute(
            "SELECT d.*, a.current FROM deployments d JOIN apps a ON a.name=d.app "
            "WHERE a.tenant=? ORDER BY d.id DESC LIMIT 100",
            (tenant["slug"],),
        ).fetchall()
    return [service.version_view(row, row["current"]) for row in rows]


@router.get("/apps/{name}/history")
def history(name: str, user: CurrentUser) -> list[schemas.Version]:
    app = service.find(user, name)
    with database() as db:
        rows = db.execute(
            "SELECT * FROM deployments WHERE app=? ORDER BY id DESC LIMIT 20", (name,)
        ).fetchall()
    return [service.version_view(row, app["current"]) for row in rows]


@router.get("/apps/{name}/deployments/{version}")
def deployment_log(name: str, version: int, user: CurrentUser) -> schemas.DeploymentLog:
    service.find(user, name)
    live = registry.progress.get(name)
    if live and live.id == version:
        output = "\n".join(live.log)[-KEEP_LOG:]
        return schemas.DeploymentLog(
            log=output, status="building", stage=live.stage, progress=live.fraction
        )
    with database() as db:
        row = db.execute(
            "SELECT log, status FROM deployments WHERE app=? AND id=?", (name, version)
        ).fetchone()
    if not row:
        raise NotFound("No such deployment.")
    return schemas.DeploymentLog(log=row["log"], status=row["status"])


@router.get("/apps/{name}/deployments/{version}/changes")
def changes(name: str, version: int, user: CurrentUser) -> schemas.Changes:
    """Files added, changed and removed since the last version that worked."""
    service.find(user, name)
    query = "SELECT m.dep, m.files FROM manifests m JOIN deployments d ON d.id=m.dep WHERE d.app=?"
    with database() as db:
        new = db.execute(f"{query} AND d.id=?", (name, version)).fetchone()
        old = db.execute(
            f"{query} AND d.id<? AND d.status IN ('ok','expired') ORDER BY d.id DESC LIMIT 1",
            (name, version),
        ).fetchone()
    if not new:
        return schemas.Changes(known=False)
    after = read_fingerprint(new["files"])
    if not old:
        return schemas.Changes(known=True, files=len(after))
    before = read_fingerprint(old["files"])
    added, removed = sorted(after.keys() - before.keys()), sorted(before.keys() - after.keys())
    changed = sorted(f for f in after.keys() & before.keys() if after[f][0] != before[f][0])
    counts = schemas.ChangeCounts(added=len(added), changed=len(changed), removed=len(removed))
    return schemas.Changes(
        known=True,
        since=old["dep"],
        files=len(after),
        counts=counts,
        added=added[:MAX_FILES_SHOWN],
        changed=changed[:MAX_FILES_SHOWN],
        removed=removed[:MAX_FILES_SHOWN],
    )


@router.post("/apps/{name}/rollback")
def rollback(name: str, body: schemas.RollbackRequest, user: CurrentUser) -> schemas.RolledBack:
    """Make another kept version live. Without an id: the one before the current one."""
    service.find(user, name, "contributor")
    with registry.exclusive(name):
        app = service.find(user, name, "contributor")
        current = app["current"] or 0
        with database() as db:
            which = "id=?" if body.id else "id<?"
            version = value(
                db,
                f"SELECT id FROM deployments WHERE app=? AND status='ok' AND {which} "  # noqa: S608
                "ORDER BY id DESC LIMIT 1",
                name,
                body.id or current,
            )
        if not version:
            raise NotFound("No such version to go back to. See: ch history")
        notes = service.redeploy(app, version, service.env_of(app))
        with database() as db:
            db.execute("UPDATE apps SET current=? WHERE name=?", (version, name))
            previewed = value(db, "SELECT dep FROM previews WHERE app=?", name)
        if previewed == version:
            previews.close(name)
    text = (
        f"Made version {version} live" if version > current else f"Rolled back to version {version}"
    )
    service.note(app, user["name"], text)
    return schemas.RolledBack(deployment=version, notes=notes)


@router.post("/apps/{name}/preview")
def open_preview(
    name: str, body: schemas.PreviewRequest, user: CurrentUser
) -> schemas.PreviewOpened:
    service.find(user, name, "contributor")
    with registry.exclusive(name):
        app = service.find(user, name, "contributor")
        with database() as db:
            row = db.execute(
                "SELECT id, inner_port FROM deployments WHERE app=? AND id=? AND status='ok'",
                (name, body.id),
            ).fetchone()
        if not row:
            raise NotFound("That version is no longer kept.")
        notes: list[str] = []
        shown = previews.start(app, row["id"], row["inner_port"], user["name"], notes.append)
    service.note(app, user["name"], f"Opened a preview of version {row['id']}")
    return schemas.PreviewOpened(**dict(shown), notes=notes)


@router.delete("/apps/{name}/preview")
def close_preview(name: str, user: CurrentUser) -> schemas.Ok:
    app = service.find(user, name, "contributor")
    with registry.exclusive(name):
        if previews.close(name):
            service.note(app, user["name"], "Closed the preview")
    return schemas.Ok()


@router.post("/apps/{name}/{action}")
def run_action(
    name: str, action: Literal["start", "stop", "restart"], user: CurrentUser
) -> schemas.Ok:
    app = service.find(user, name, "contributor")
    with registry.exclusive(name):
        result = docker(action, container(name))
    if result.returncode:
        raise ApiError(result.stdout.strip())
    service.note(app, user["name"], ACTIONS[action])
    return schemas.Ok()
