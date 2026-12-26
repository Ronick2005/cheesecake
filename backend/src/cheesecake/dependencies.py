"""What endpoints need to know about a request: who is asking, from where, for which tenant."""

import time
from typing import Annotated

from fastapi import Depends, Header
from starlette.requests import HTTPConnection

from .config import MEGABYTE, settings
from .database import Row, database, value
from .errors import ApiError, NotLoggedIn
from .security import token_hash
from .services import tenants

PORTAL_UPLOAD = 95 * MEGABYTE  # Cloudflare refuses requests over 100 MB on its free plan


def is_via_portal(connection: HTTPConnection) -> bool:
    """True for requests that came through our own proxy, which only listens on this machine."""
    host = connection.headers.get("host", "").split(":")[0].lower()
    address = connection.client.host if connection.client else ""
    return bool(settings.portal_host) and (host, address) == (
        settings.portal_host,
        settings.local_address,
    )


def visitor_address(connection: HTTPConnection) -> str:
    """The visitor's address. Only our own proxy may say it is someone else's."""
    if is_via_portal(connection):
        return connection.headers.get("x-real-ip") or "portal"
    return connection.client.host if connection.client else "unknown"


def upload_limit(connection: HTTPConnection) -> int:
    limit = settings.max_upload
    return min(limit, PORTAL_UPLOAD) if is_via_portal(connection) else limit


def base_url(connection: HTTPConnection) -> str:
    """The address people used to reach this server."""
    host = connection.headers.get("host", "")
    if not host or not all(c.isalnum() or c in ".-:" for c in host):
        raise ApiError("Bad Host header.")
    secure = connection.headers.get("x-forwarded-proto") == "https"
    return f"{'https' if secure else 'http'}://{host}"


def bearer_token(authorization: Annotated[str, Header()] = "") -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme != "Bearer" or not token:
        raise NotLoggedIn("Not logged in, or the login has expired. Run: ch login")
    return token


def current_user(token: Annotated[str, Depends(bearer_token)]) -> Row:
    with database() as db:
        user: Row | None = db.execute(
            "SELECT u.name, u.admin FROM tokens t JOIN users u ON u.name=t.user "
            "WHERE t.hash=? AND t.expires>?",
            (token_hash(token), int(time.time())),
        ).fetchone()
    if not user:
        raise NotLoggedIn("Not logged in, or the login has expired. Run: ch login")
    return user


def current_admin(user: Annotated[Row, Depends(current_user)]) -> Row:
    if not user["admin"]:
        raise ApiError("Only an admin can do that.", 403)
    return user


class TenantAccess:
    """The tenant from the X-Tenant header, or the user's first one."""

    def __init__(self, need: str) -> None:
        self.need = need

    def __call__(
        self,
        user: Annotated[Row, Depends(current_user)],
        x_tenant: Annotated[str, Header()] = "",
    ) -> Row:
        slug = x_tenant
        if not slug:
            with database() as db:
                first = "SELECT tenant FROM members WHERE user=? ORDER BY rowid LIMIT 1"
                slug = value(db, first, user["name"])
        if not slug:
            raise ApiError("You are not in a tenant yet. Create one or ask for an invite.")
        tenant = tenants.membership(user, slug, self.need)
        if self.need != "reader":
            tenants.must_be_active(tenant)
        return tenant


CurrentUser = Annotated[Row, Depends(current_user)]
CurrentAdmin = Annotated[Row, Depends(current_admin)]
BearerToken = Annotated[str, Depends(bearer_token)]
Visitor = Annotated[str, Depends(visitor_address)]
ViaPortal = Annotated[bool, Depends(is_via_portal)]
UploadLimit = Annotated[int, Depends(upload_limit)]
BaseUrl = Annotated[str, Depends(base_url)]
ReadableTenant = Annotated[Row, Depends(TenantAccess("reader"))]
WritableTenant = Annotated[Row, Depends(TenantAccess("contributor"))]
