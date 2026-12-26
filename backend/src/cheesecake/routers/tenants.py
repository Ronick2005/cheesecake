"""Tenants, their members and invites."""

import time

from fastapi import APIRouter

from .. import schemas
from ..config import settings
from ..database import Connection, database, value
from ..dependencies import CurrentUser
from ..errors import Conflict, NotFound, TooManyRequests
from ..runtime import state_lock
from ..services import tenants as service

router = APIRouter(prefix="/api", tags=["tenants"])

MAX_WAITING_PER_USER = 3


@router.post("/tenants")
def create_tenant(body: schemas.NewTenant, user: CurrentUser) -> schemas.TenantSlug:
    with state_lock, database() as db:
        waiting = value(
            db,
            "SELECT count(*) FROM members m JOIN tenants t ON t.slug=m.tenant "
            "WHERE m.user=? AND t.status='pending'",
            user["name"],
        )
        if waiting >= MAX_WAITING_PER_USER:
            raise TooManyRequests("You already have three tenants waiting for approval.")
        status = service.status_for_new(user["admin"])
        slug = service.create_tenant(db, body.name, user["name"], status)
    return schemas.TenantSlug(slug=slug)


@router.get("/tenants/{slug}")
def get_tenant(slug: str, user: CurrentUser) -> schemas.Tenant:
    tenant = service.membership(user, slug)
    with database() as db:
        members = db.execute(
            "SELECT user, role FROM members WHERE tenant=? ORDER BY user", (slug,)
        ).fetchall()
        invites = db.execute(
            "SELECT id, role, created_by, expires FROM invites WHERE tenant=? AND expires>?",
            (slug, int(time.time())),
        ).fetchall()
        apps = value(db, "SELECT count(*) FROM apps WHERE tenant=?", slug)
    return schemas.Tenant.model_validate(
        {
            **tenant,
            "members": members,
            "invites": invites if tenant["role"] == "owner" else [],
            "apps": apps,
            "max_apps": settings.tenant_max_apps,
        }
    )


@router.delete("/tenants/{slug}")
def delete_tenant(slug: str, user: CurrentUser) -> schemas.Ok:
    service.membership(user, slug, "owner")
    with state_lock, database() as db:
        if value(db, "SELECT 1 FROM apps WHERE tenant=?", slug):
            raise Conflict("Delete the tenant's apps first.")
        db.execute("DELETE FROM events WHERE tenant=?", (slug,))
        db.execute("DELETE FROM tenants WHERE slug=?", (slug,))
    return schemas.Ok()


@router.get("/tenants/{slug}/activity")
def activity(slug: str, user: CurrentUser) -> list[schemas.Event]:
    service.membership(user, slug)
    with database() as db:
        rows = db.execute(
            "SELECT app, user, at, text FROM events WHERE tenant=? ORDER BY id DESC LIMIT 200",
            (slug,),
        ).fetchall()
    return [schemas.Event.model_validate(row) for row in rows]


# ---- members


def _role(db: Connection, slug: str, name: str) -> str:
    role: str | None = value(db, "SELECT role FROM members WHERE tenant=? AND user=?", slug, name)
    if not role:
        raise NotFound(f"'{name}' is not a member.")
    return role


def _keep_an_owner(db: Connection, slug: str, old_role: str) -> None:
    owners = value(db, "SELECT count(*) FROM members WHERE tenant=? AND role='owner'", slug)
    if old_role == "owner" and owners == 1:
        raise Conflict("A tenant needs at least one owner. Make someone else owner first.")


@router.post("/tenants/{slug}/members/{name}")
def change_role(slug: str, name: str, body: schemas.RoleRequest, user: CurrentUser) -> schemas.Ok:
    service.membership(user, slug, "owner")
    with state_lock, database() as db:
        old = _role(db, slug, name)
        if body.role != "owner":
            _keep_an_owner(db, slug, old)
        db.execute("UPDATE members SET role=? WHERE tenant=? AND user=?", (body.role, slug, name))
        service.record(db, slug, None, user["name"], f"Changed {name} to {body.role}")
    return schemas.Ok()


@router.delete("/tenants/{slug}/members/{name}")
def remove_member(slug: str, name: str, user: CurrentUser) -> schemas.Ok:
    """Owners remove others. Anyone may remove themselves."""
    leaving = name == user["name"]
    service.membership(user, slug, "reader" if leaving else "owner")
    with state_lock, database() as db:
        _keep_an_owner(db, slug, _role(db, slug, name))
        db.execute("DELETE FROM members WHERE tenant=? AND user=?", (slug, name))
        text = "Left the tenant" if leaving else f"Removed {name}"
        service.record(db, slug, None, user["name"], text)
    return schemas.Ok()


# ---- invites


@router.post("/tenants/{slug}/invites")
def create_invite(slug: str, body: schemas.RoleRequest, user: CurrentUser) -> schemas.NewInvite:
    service.membership(user, slug, "owner")
    with database() as db:
        code = service.create_invite(db, slug, body.role, user["name"])
    return schemas.NewInvite(code=code, role=body.role)


@router.delete("/tenants/{slug}/invites/{invite_id}")
def delete_invite(slug: str, invite_id: int, user: CurrentUser) -> schemas.Ok:
    service.membership(user, slug, "owner")
    with database() as db:
        db.execute("DELETE FROM invites WHERE id=? AND tenant=?", (invite_id, slug))
    return schemas.Ok()


@router.get("/invites/{code}")
def show_invite(code: str) -> schemas.InviteInfo:
    with database() as db:
        invite = service.find_invite(db, code)
    return schemas.InviteInfo(tenant=invite["name"], role=invite["role"], by=invite["created_by"])


@router.post("/invites/{code}")
def accept_invite(code: str, user: CurrentUser) -> schemas.TenantSlug:
    with state_lock, database() as db:
        invite = service.find_invite(db, code)
        service.join(db, invite, user["name"])
    return schemas.TenantSlug(slug=invite["tenant"])
