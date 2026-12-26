"""Connecting apps to GitHub branches."""

import json

from fastapi import APIRouter

from .. import schemas
from ..database import Row, database, value
from ..dependencies import CurrentUser, WritableTenant
from ..errors import ApiError, Conflict
from ..runtime import apps as registry
from ..runtime import state_lock
from ..services import apps as app_service
from ..services import github, tenants
from ..services.deployments import queue_from_github

router = APIRouter(prefix="/api", tags=["github"])


@router.post("/repos/check")
def check_repo(body: schemas.RepoCheck, tenant: WritableTenant) -> schemas.Repo:
    repo = github.parse_repo(body.repo)
    try:
        access = github.open_repo(tenant["slug"], repo)
    except github.GitError:
        return schemas.Repo(
            repo=repo,
            needs_key=True,
            public_key=github.ensure_key(tenant["slug"], repo)["public"],
            add_url=f"https://github.com/{repo}/settings/keys/new",
        )
    if not access.branches:
        raise ApiError(f"{repo} is empty. Push something to it first.")
    names = sorted(access.branches, key=lambda b: (b != access.default, b.lower()))
    return schemas.Repo(
        repo=repo, private=access.private, default=access.default, branches=names[:200]
    )


def _open(tenant: str, repo: str) -> github.Access:
    try:
        return github.open_repo(tenant, repo)
    except github.GitError:
        raise ApiError(
            f"Cannot open {repo}. If it is private, add its key on GitHub first."
        ) from None


def _commit(access: github.Access, repo: str, branch: str) -> str:
    if branch not in access.branches:
        raise ApiError(f"{repo} has no branch called '{branch}'.")
    return access.branches[branch]


@router.post("/repos/deploy")
def deploy_repo(
    body: schemas.RepoDeploy, user: CurrentUser, tenant: WritableTenant
) -> schemas.RepoDeployed:
    """Create one app per chosen branch and start deploying them."""
    repo = github.parse_repo(body.repo)
    access = _open(tenant["slug"], repo)
    names = [wanted.name for wanted in body.branches]
    with state_lock, database() as db:
        for wanted in body.branches:
            name = wanted.name
            app_service.check_name(name)
            link = {
                "repo": repo,
                "branch": wanted.branch,
                "seen": _commit(access, repo, wanted.branch),
                "root": body.root,
                "port": body.port,
                "private": access.private,
                "auto": body.auto,
            }
            if value(db, "SELECT 1 FROM apps WHERE name=?", name):
                raise Conflict(f"The name '{name}' is taken. Pick another.")
            app_service.create(db, user["name"], tenant, name)
            db.execute(
                "UPDATE apps SET env=?, dockerfile=? WHERE name=?",
                (json.dumps(body.env), body.dockerfile, name),
            )
            github.save_link(db, name, link, user["name"])
            text = f"Connected {repo}, branch {wanted.branch},"
            tenants.record(db, tenant["slug"], name, user["name"], text)
    for name in names:
        queue_from_github(name, user["name"])
    return schemas.RepoDeployed(apps=names)


@router.post("/apps/{name}/source")
def set_source(name: str, body: schemas.SourceChange, user: CurrentUser) -> schemas.Ok:
    """Connect an app to a branch, or change how it is connected."""
    app = app_service.find(user, name, "contributor")
    changes = body.model_dump(exclude_unset=True)
    with database() as db:
        old: Row | None = db.execute("SELECT * FROM links WHERE app=?", (name,)).fetchone()
        if old and set(changes) == {"auto"}:
            db.execute("UPDATE links SET auto=? WHERE app=?", (bool(body.auto), name))
            text = f"Turned automatic deployments {'on' if body.auto else 'off'}"
            tenants.record(db, app["tenant"], name, user["name"], text)
            return schemas.Ok()

    defaults = {"repo": "", "branch": "", "root": "", "port": None, "auto": True}
    link = {**defaults, **(old or {}), **changes}
    link["root"] = link["root"] or ""
    link["auto"] = link["auto"] is not False and link["auto"] != 0
    link["repo"] = github.parse_repo(link["repo"] or "")
    access = _open(app["tenant"], link["repo"])
    link["seen"] = _commit(access, link["repo"], link["branch"])
    link["private"] = access.private
    with database() as db:
        github.save_link(db, name, link, user["name"])
        text = f"Connected {link['repo']}, branch {link['branch']},"
        tenants.record(db, app["tenant"], name, user["name"], text)
    queue_from_github(name, user["name"])
    return schemas.Ok()


@router.delete("/apps/{name}/source")
def disconnect(name: str, user: CurrentUser) -> schemas.Ok:
    app = app_service.find(user, name, "contributor")
    with database() as db:
        github.drop_link(db, app)
        tenants.record(db, app["tenant"], name, user["name"], "Disconnected GitHub")
    return schemas.Ok()


@router.post("/apps/{name}/source/deploy")
def deploy_newest(name: str, user: CurrentUser) -> schemas.Ok:
    app_service.find(user, name, "contributor")
    with database() as db:
        if not value(db, "SELECT 1 FROM links WHERE app=?", name):
            raise ApiError(f"'{name}' is not connected to GitHub.")
    if registry.is_queued(name) or registry.is_busy(name):
        raise Conflict(f"'{name}' is already being changed. Try again shortly.")
    queue_from_github(name, user["name"])
    return schemas.Ok()
