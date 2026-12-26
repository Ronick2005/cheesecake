"""Users, tenants, members, invites and the activity log."""

import re
import secrets
import time

from ..config import settings
from ..database import Connection, Row, database, value
from ..errors import ApiError, Conflict, Forbidden, NotFound
from ..security import DAY, hash_password, token_hash

RANK = {"reader": 1, "contributor": 2, "owner": 3}
NAME = re.compile(r"[a-z][a-z0-9-]{1,38}[a-z0-9]")
INVITE_DAYS = 7


def record(db: Connection, tenant: str, app: str | None, user: str, text: str) -> None:
    """Add a line to the tenant's activity."""
    db.execute(
        "INSERT INTO events(tenant,app,user,at,text) VALUES(?,?,?,?,?)",
        (tenant, app, user, int(time.time()), text),
    )


# ---- users


def check_account(name: str, password: str) -> None:
    if not NAME.fullmatch(name):
        raise ApiError(
            "Usernames use 3-40 lowercase letters, digits and dashes, and start with a letter."
        )
    if len(password) < 10:
        raise ApiError("Passwords need at least 10 characters.")


def user_exists(db: Connection, name: str) -> bool:
    return bool(value(db, "SELECT 1 FROM users WHERE name=?", name))


def create_user(db: Connection, name: str, password: str, admin: bool = False) -> None:
    check_account(name, password)
    db.execute("INSERT INTO users VALUES(?,?,?)", (name, hash_password(password), int(admin)))


def set_password(name: str, password: str) -> None:
    """Also signs the user out everywhere."""
    check_account(name, password)
    with database() as db:
        db.execute("UPDATE users SET pw=? WHERE name=?", (hash_password(password), name))
        db.execute("DELETE FROM tokens WHERE user=?", (name,))


# ---- tenants


def create_tenant(db: Connection, title: str, user: str, status: str) -> str:
    title = " ".join(title.split())
    if not 2 <= len(title) <= 40:
        raise ApiError("Tenant names need 2 to 40 characters.")
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if not base[:1].isalpha():
        base = f"team-{base}".strip("-")
    slug, number = base, 1
    while value(db, "SELECT 1 FROM tenants WHERE slug=?", slug):
        number += 1
        slug = f"{base}-{number}"
    db.execute("INSERT INTO tenants VALUES(?,?,?,?)", (slug, title, status, int(time.time())))
    db.execute("INSERT INTO members VALUES(?,?,'owner')", (slug, user))
    record(db, slug, None, user, "Created the tenant")
    return slug


def membership(user: Row, slug: str, need: str = "reader") -> Row:
    """The tenant and the user's role in it. Server admins count as owners everywhere."""
    with database() as db:
        tenant = db.execute("SELECT * FROM tenants WHERE slug=?", (slug,)).fetchone()
        role = value(db, "SELECT role FROM members WHERE tenant=? AND user=?", slug, user["name"])
    if user["admin"]:
        role = "owner"
    if not tenant or not role:
        raise NotFound(f"You are not in a tenant called '{slug}'.")
    if RANK[role] < RANK[need]:
        raise Forbidden(f"This needs the {need} role in {tenant['name']}. You are a {role}.")
    return {**tenant, "role": role}


def must_be_active(tenant: Row) -> None:
    if tenant["status"] == "pending":
        raise Forbidden(f"The tenant {tenant['name']} is waiting for a server admin to approve it.")
    if tenant["status"] != "active":
        raise Forbidden(f"The tenant {tenant['name']} is suspended. Contact the server admin.")


def status_for_new(admin: bool = False) -> str:
    return "active" if admin or settings.signup == "open" else "pending"


# ---- invites


def create_invite(db: Connection, tenant: str, role: str, user: str) -> str:
    code, now = secrets.token_urlsafe(18), int(time.time())
    db.execute("DELETE FROM invites WHERE expires<?", (now,))
    db.execute(
        "INSERT INTO invites(hash,tenant,role,created_by,expires) VALUES(?,?,?,?,?)",
        (token_hash(code), tenant, role, user, now + INVITE_DAYS * DAY),
    )
    record(db, tenant, None, user, f"Created an invite for a {role}")
    return code


def find_invite(db: Connection, code: str) -> Row:
    row: Row | None = db.execute(
        "SELECT i.*, t.name FROM invites i JOIN tenants t ON t.slug=i.tenant "
        "WHERE i.hash=? AND i.expires>?",
        (token_hash(code), int(time.time())),
    ).fetchone()
    if not row:
        raise NotFound("This invite has been used or has expired. Ask for a new one.")
    return row


def join(db: Connection, invite: Row, user: str) -> None:
    if value(db, "SELECT 1 FROM members WHERE tenant=? AND user=?", invite["tenant"], user):
        raise Conflict(f"You are already a member of {invite['name']}.")
    db.execute("INSERT INTO members VALUES(?,?,?)", (invite["tenant"], user, invite["role"]))
    db.execute("DELETE FROM invites WHERE id=?", (invite["id"],))
    record(db, invite["tenant"], None, user, f"Joined as {invite['role']}")
