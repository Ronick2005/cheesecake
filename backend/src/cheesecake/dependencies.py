"""What endpoints need to know about a request: who is asking, from where, for which tenant."""

from typing import Annotated

from fastapi import Depends, Header
from starlette.requests import HTTPConnection

from .config import MEGABYTE, settings
from .database import Row, database, value
from .errors import ApiError, Forbidden, NeedsCode, NotLoggedIn
from .services import sessions, tenants
from .services.audit import Visit, device_name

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


def caller(token: Annotated[str, Depends(bearer_token)]) -> Row:
    """A signed-in person or a script with an API token."""
    return sessions.find(token)


def current_user(user: Annotated[Row, Depends(caller)]) -> Row:
    if not user["session"]:
        raise Forbidden("API tokens are for apps only. Sign in to change accounts and tenants.")
    return user


def confirmed_user(user: Annotated[Row, Depends(current_user)]) -> Row:
    """For changes that would let a thief stay: asks for a fresh code."""
    if not sessions.is_confirmed(user):
        raise NeedsCode
    return user


def _admin(user: Row) -> Row:
    if not user["admin"]:
        raise Forbidden("Only an admin can do that.")
    return user


def current_admin(user: Annotated[Row, Depends(current_user)]) -> Row:
    return _admin(user)


def confirmed_admin(user: Annotated[Row, Depends(current_user)]) -> Row:
    return confirmed_user(_admin(user))


def visit(connection: HTTPConnection) -> Visit:
    device = device_name(connection.headers.get("user-agent", ""))
    return Visit(visitor_address(connection), device, is_via_portal(connection))


def from_our_pages(connection: HTTPConnection) -> None:
    """For the few endpoints that read a cookie.

    Apps live on sister addresses of the portal, and browsers count those as the same site. So the
    cookie's SameSite rule does not keep them out, but these two headers do. No page can fake them.
    """
    origin = connection.headers.get("origin")
    site = connection.headers.get("sec-fetch-site")
    if (origin and origin != base_url(connection)) or site not in (None, "same-origin"):
        raise Forbidden("This request came from another website.")


class TenantAccess:
    """The tenant from the X-Tenant header, or the user's first one."""

    def __init__(self, need: str) -> None:
        self.need = need

    def __call__(
        self,
        user: Annotated[Row, Depends(caller)],
        x_tenant: Annotated[str, Header()] = "",
    ) -> Row:
        slug = x_tenant or user.get("only_tenant", "")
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


Caller = Annotated[Row, Depends(caller)]
CurrentUser = Annotated[Row, Depends(current_user)]
ConfirmedUser = Annotated[Row, Depends(confirmed_user)]
CurrentAdmin = Annotated[Row, Depends(current_admin)]
ConfirmedAdmin = Annotated[Row, Depends(confirmed_admin)]
CurrentVisit = Annotated[Visit, Depends(visit)]
FromOurPages = Depends(from_our_pages)
UploadLimit = Annotated[int, Depends(upload_limit)]
BaseUrl = Annotated[str, Depends(base_url)]
ReadableTenant = Annotated[Row, Depends(TenantAccess("reader"))]
WritableTenant = Annotated[Row, Depends(TenantAccess("contributor"))]
