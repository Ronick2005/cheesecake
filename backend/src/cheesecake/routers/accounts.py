"""Sign-up, sign-in and everything about your own account."""

from fastapi import APIRouter

from .. import __version__, schemas
from ..config import settings
from ..database import database, value
from ..dependencies import BearerToken, CurrentUser, UploadLimit, ViaPortal, Visitor
from ..errors import Conflict, Forbidden, NotLoggedIn, TooManyRequests
from ..runtime import state_lock
from ..security import (
    DUMMY_HASH,
    create_token,
    login_limiter,
    signup_limiter,
    token_hash,
    verify_password,
)
from ..services import tenants
from ..services.logins import login_requests

router = APIRouter(prefix="/api", tags=["accounts"])

SESSION_DAYS, CI_TOKEN_DAYS = 30, 365
MAX_WAITING = 50  # tenants waiting for approval


def _package_server() -> str:
    from cheesecake_cli.default_server import DEFAULT_SERVER

    return DEFAULT_SERVER


@router.get("/config")
def config() -> schemas.ServerConfig:
    return schemas.ServerConfig(
        version=__version__,
        signup=settings.signup,
        domain=settings.domain,
        portal=settings.portal_url,
        max_apps=settings.tenant_max_apps,
        package=settings.package,
        package_server=_package_server(),
    )


@router.post("/login")
def login(body: schemas.LoginRequest, visitor: Visitor) -> schemas.LoginResponse:
    login_limiter.check(visitor, body.user)
    with database() as db:
        user = db.execute("SELECT * FROM users WHERE name=?", (body.user,)).fetchone()
    if not verify_password(body.password, user["pw"] if user else DUMMY_HASH) or not user:
        login_limiter.failed(visitor, body.user)
        raise NotLoggedIn("Wrong username or password.")
    token = create_token(user["name"], SESSION_DAYS)
    return schemas.LoginResponse(token=token, user=user["name"], admin=user["admin"])


@router.post("/signup")
def signup(
    body: schemas.SignupRequest, visitor: Visitor, via_portal: ViaPortal
) -> schemas.LoginResponse:
    if settings.signup == "closed" and not body.invite:
        raise Forbidden("Sign-up is by invite only on this server.")
    tenants.check_account(body.user, body.password)
    with state_lock:
        signup_limiter.check(visitor, 5 if via_portal else 20)
        with database() as db:
            if tenants.user_exists(db, body.user):
                raise Conflict(f"The username '{body.user}' is taken.")
            invite = tenants.find_invite(db, body.invite) if body.invite else None
            waiting = value(db, "SELECT count(*) FROM tenants WHERE status='pending'")
            if not invite and waiting >= MAX_WAITING:
                raise TooManyRequests("Too many people are waiting for approval. Try again later.")
            tenants.create_user(db, body.user, body.password)
            if invite:
                tenants.join(db, invite, body.user)
            else:
                tenants.create_tenant(db, body.tenant, body.user, tenants.status_for_new())
        signup_limiter.used(visitor)
    return schemas.LoginResponse(token=create_token(body.user, SESSION_DAYS), user=body.user)


@router.post("/logout")
def logout(_: CurrentUser, token: BearerToken) -> schemas.Ok:
    with database() as db:
        db.execute("DELETE FROM tokens WHERE hash=?", (token_hash(token),))
    return schemas.Ok()


@router.get("/me")
def me(user: CurrentUser, max_upload: UploadLimit) -> schemas.Me:
    with database() as db:
        rows = db.execute(
            "SELECT t.slug, t.name, t.status, m.role FROM members m "
            "JOIN tenants t ON t.slug=m.tenant WHERE m.user=? ORDER BY m.rowid",
            (user["name"],),
        ).fetchall()
    memberships = [schemas.Membership.model_validate(row) for row in rows]
    return schemas.Me(
        user=user["name"], admin=user["admin"], max_upload=max_upload, tenants=memberships
    )


@router.post("/token")
def create_ci_token(user: CurrentUser) -> schemas.Token:
    return schemas.Token(token=create_token(user["name"], CI_TOKEN_DAYS))


@router.post("/passwd")
def change_password(body: schemas.PasswordChange, user: CurrentUser) -> schemas.Ok:
    with database() as db:
        stored = value(db, "SELECT pw FROM users WHERE name=?", user["name"])
    if not verify_password(body.old, stored):
        raise Forbidden("The current password is wrong.")
    tenants.set_password(user["name"], body.new)
    return schemas.Ok()


# ---- ch login: the terminal asks for a code, a signed-in browser approves it


@router.post("/device")
def start_device_login(body: schemas.DeviceStart, visitor: Visitor) -> schemas.DeviceCode:
    code, secret = login_requests.start(body.host, visitor)
    return schemas.DeviceCode(code=code, secret=secret)


@router.post("/device/poll")
def poll_device_login(body: schemas.DevicePoll) -> schemas.DevicePollResult:
    user = login_requests.poll(body.secret)
    if not user:
        return schemas.DevicePollResult(pending=True)
    return schemas.DevicePollResult(token=create_token(user, SESSION_DAYS), user=user)


@router.get("/device/{code}")
def show_device_login(code: str, _: CurrentUser) -> schemas.DeviceInfo:
    request = login_requests.find(code)
    return schemas.DeviceInfo(host=request.host, ip=request.address)


@router.post("/device/{code}/approve")
def approve_device_login(code: str, user: CurrentUser) -> schemas.Ok:
    login_requests.approve(code, user["name"])
    return schemas.Ok()
