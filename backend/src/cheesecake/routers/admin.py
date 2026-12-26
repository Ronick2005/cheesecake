"""For server admins: every tenant, every user and the machine itself."""

import contextlib
import os
import secrets
import shutil
from pathlib import Path

from fastapi import APIRouter

from .. import schemas
from ..config import settings
from ..database import database
from ..dependencies import CurrentAdmin
from ..errors import ApiError, Conflict, NotFound
from ..runtime import apps as registry
from ..services import apps as app_service
from ..services import previews, tenants
from ..services.docker import container, docker

router = APIRouter(prefix="/api", tags=["admin"])


def _memory() -> dict[str, int]:
    with contextlib.suppress(OSError, ValueError, KeyError):
        lines = (line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())
        sizes = {name: int(text.split()[0]) * 1024 for name, text in lines}
        total = sizes["MemTotal"]
        return {"mem_total": total, "mem_used": total - sizes["MemAvailable"]}
    return {}


def _host() -> schemas.Host:
    disk = shutil.disk_usage(settings.data)
    return schemas.Host(
        **_memory(),
        disk_used=disk.used,
        disk_total=disk.total,
        load=os.getloadavg()[0],
        cpus=os.cpu_count() or 1,
    )


@router.get("/admin")
def overview(_: CurrentAdmin) -> schemas.Overview:
    with database() as db:
        tenant_rows = db.execute(
            "SELECT t.*, (SELECT count(*) FROM apps a WHERE a.tenant=t.slug) AS apps, "
            "(SELECT count(*) FROM members m WHERE m.tenant=t.slug) AS members, "
            "(SELECT group_concat(user, ', ') FROM members m "
            " WHERE m.tenant=t.slug AND role='owner') AS owners "
            "FROM tenants t ORDER BY t.status='pending' DESC, t.name"
        ).fetchall()
        user_rows = db.execute(
            "SELECT u.name, u.admin, (SELECT group_concat(t.name, ', ') FROM members m "
            "JOIN tenants t ON t.slug=m.tenant WHERE m.user=u.name) AS tenants "
            "FROM users u ORDER BY u.name"
        ).fetchall()
        app_rows = db.execute("SELECT * FROM apps ORDER BY name").fetchall()
    return schemas.Overview(
        tenants=[schemas.TenantSummary.model_validate(row) for row in tenant_rows],
        users=[schemas.UserSummary.model_validate(row) for row in user_rows],
        apps=app_service.views(app_rows),
        host=_host(),
    )


@router.post("/admin/tenants/{slug}")
def set_tenant_status(
    slug: str, body: schemas.TenantStatusChange, admin: CurrentAdmin
) -> schemas.Ok:
    """Approve, suspend or resume a tenant. Its apps stop and start along with it."""
    suspend = body.status == "suspended"
    with database() as db:
        tenant = db.execute("SELECT * FROM tenants WHERE slug=?", (slug,)).fetchone()
        if not tenant:
            raise NotFound("No such tenant.")
        db.execute("UPDATE tenants SET status=? WHERE slug=?", (body.status, slug))
        approved = "Approved" if tenant["status"] == "pending" else "Resumed"
        text = f"{'Suspended' if suspend else approved} the tenant"
        tenants.record(db, slug, None, admin["name"], text)
        rows = db.execute(
            "SELECT name FROM apps WHERE tenant=? AND current IS NOT NULL", (slug,)
        ).fetchall()
    if body.status != tenant["status"]:
        for row in rows:
            with registry.lock(row["name"]):
                previews.close(row["name"])
                docker("stop" if suspend else "start", container(row["name"]))
    return schemas.Ok()


@router.post("/admin/users/{name}/password")
def reset_password(name: str, _: CurrentAdmin) -> schemas.NewPassword:
    with database() as db:
        if not tenants.user_exists(db, name):
            raise NotFound(f"No user called '{name}'.")
    password = secrets.token_urlsafe(12)
    tenants.set_password(name, password)
    return schemas.NewPassword(password=password)


@router.get("/users")
def list_users(_: CurrentAdmin) -> list[schemas.User]:
    with database() as db:
        rows = db.execute("SELECT name, admin FROM users ORDER BY name").fetchall()
    return [schemas.User.model_validate(row) for row in rows]


@router.post("/users")
def add_user(body: schemas.NewUser, _: CurrentAdmin) -> schemas.CreatedUser:
    password = secrets.token_urlsafe(12)
    with database() as db:
        if tenants.user_exists(db, body.name):
            raise Conflict(f"User '{body.name}' already exists.")
        tenants.create_user(db, body.name, password, body.admin)
        tenants.create_tenant(db, body.name, body.name, "active")
    return schemas.CreatedUser(name=body.name, password=password)


@router.delete("/users/{name}")
def delete_user(name: str, admin: CurrentAdmin) -> schemas.Ok:
    if name == admin["name"]:
        raise ApiError("You cannot remove yourself.")
    with database() as db:
        # Tenants that would be left without an owner go to the admin.
        orphans = db.execute(
            "SELECT tenant FROM members m WHERE user=? AND role='owner' AND NOT EXISTS("
            "SELECT 1 FROM members o WHERE o.tenant=m.tenant AND o.role='owner' "
            "AND o.user<>m.user)",
            (name,),
        ).fetchall()
        for row in orphans:
            db.execute(
                "INSERT OR REPLACE INTO members VALUES(?,?,'owner')", (row["tenant"], admin["name"])
            )
        if not db.execute("DELETE FROM users WHERE name=?", (name,)).rowcount:
            raise NotFound(f"No user called '{name}'.")
    return schemas.Ok()
