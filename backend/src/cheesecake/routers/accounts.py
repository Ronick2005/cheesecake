"""Signing up and signing in, for browsers and terminals.

Signing in takes two requests. The first checks a password, GitHub or Google, and returns a ticket.
The second trades the ticket and a code from an authenticator app for a session.
"""

import re
import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Header, Response
from fastapi.responses import RedirectResponse

from .. import __version__, schemas
from ..config import settings
from ..database import Connection, database, value
from ..dependencies import (
    Caller,
    ConfirmedUser,
    CurrentUser,
    CurrentVisit,
    FromOurPages,
    UploadLimit,
    bearer_token,
)
from ..errors import ApiError, Conflict, Forbidden, NeedsCode, NotLoggedIn, TooManyRequests
from ..runtime import state_lock
from ..security import (
    DUMMY_HASH,
    hash_password,
    is_outdated,
    login_limiter,
    signup_limiter,
    token_hash,
    verify_password,
)
from ..services import oauth, sessions, tenants, two_step
from ..services.audit import Visit, clean, record
from ..services.logins import login_requests

router = APIRouter(prefix="/api", tags=["accounts"])

MAX_WAITING = 50  # tenants waiting for approval
# "__Host-" makes browsers refuse these cookies for, or from, any other host name.
RENEWAL_COOKIE, OAUTH_COOKIE = "__Host-ch", "__Host-ch-oauth"
RenewalCookie = Annotated[str, Cookie(alias=RENEWAL_COOKIE)]
OAuthCookie = Annotated[str, Cookie(alias=OAUTH_COOKIE)]


def _package_server() -> str:
    from cheesecake_cli.default_server import DEFAULT_SERVER

    return DEFAULT_SERVER


@router.get("/config")
def config(visit: CurrentVisit) -> schemas.ServerConfig:
    return schemas.ServerConfig.model_validate(
        {
            "version": __version__,
            "signup": settings.signup,
            "domain": settings.domain,
            "portal": settings.portal_url,
            "max_apps": settings.tenant_max_apps,
            "package": settings.package,
            "package_server": _package_server(),
            "providers": oauth.available() if visit.via_portal else [],
        }
    )


# ---- the first step


def _password_mark(db: Connection, user: str) -> str:
    """Changes with the password, so a new password makes older tickets useless."""
    return token_hash(value(db, "SELECT pw FROM users WHERE name=?", user) or "")[:16]


def _next_step(db: Connection, user: str, how: str, terminal: str = "") -> schemas.SignInStep:
    claims: dict[str, Any] = {"how": how, "terminal": terminal, "mark": _password_mark(db, user)}
    if two_step.is_set_up(db, user):
        return schemas.SignInStep(step="code", ticket=sessions.make_ticket("code", user, **claims))
    if terminal:
        raise Forbidden("Sign in to the dashboard once, to set up your second step.")
    key_id = two_step.new_key_id()
    return schemas.SignInStep(
        step="setup",
        ticket=sessions.make_ticket("setup", user, key_id=key_id, **claims),
        secret=two_step.secret_text(user, key_id),
        address=two_step.setup_address(user, key_id),
    )


@router.post("/login")
def login(
    body: schemas.LoginRequest,
    visit: CurrentVisit,
    user_agent: Annotated[str, Header()] = "",
) -> schemas.SignInStep:
    if user_agent.startswith("cheesecake-ch/") and not body.terminal:
        raise ApiError("This version of ch is too old for that. Run ch login without -u.")
    login_limiter.check(visit.address, body.user)
    with database() as db:
        user = db.execute("SELECT * FROM users WHERE name=?", (body.user,)).fetchone()
    if not verify_password(body.password, user["pw"] if user else DUMMY_HASH) or not user:
        login_limiter.failed(visit.address, body.user)
        if user:
            with database() as db:
                record(db, user["name"], visit, "Wrong password", serious=True)
        raise NotLoggedIn("Wrong username or password.")
    with database() as db:
        if is_outdated(user["pw"]):
            db.execute(
                "UPDATE users SET pw=? WHERE name=? AND pw=?",
                (hash_password(body.password), user["name"], user["pw"]),
            )
        return _next_step(db, user["name"], "a password", clean(body.terminal))


@router.post("/signup")
def signup(body: schemas.SignupRequest, visit: CurrentVisit) -> schemas.SignInStep:
    if settings.signup == "closed" and not body.invite:
        raise Forbidden("Sign-up is by invite only on this server.")
    who = sessions.read_ticket(body.ticket, "signup") if body.ticket else None
    tenants.check_username(body.user)
    with state_lock:
        signup_limiter.check(visit.address, 5 if visit.via_portal else 20)
        with database() as db:
            if tenants.user_exists(db, body.user):
                raise Conflict(f"The username '{body.user}' is taken.")
            invite = tenants.find_invite(db, body.invite) if body.invite else None
            waiting = value(db, "SELECT count(*) FROM tenants WHERE status='pending'")
            if not invite and waiting >= MAX_WAITING:
                raise TooManyRequests("Too many people are waiting for approval. Try again later.")
            tenants.create_user(db, body.user, None if who else body.password)
            if who:
                oauth.connect(db, body.user, oauth.Identity(**who["identity"]))
            if invite:
                tenants.join(db, invite, body.user)
            else:
                tenants.create_tenant(db, body.tenant, body.user, tenants.status_for_new())
            record(db, body.user, visit, "Created the account")
            step = _next_step(db, body.user, who["how"] if who else "a password")
        signup_limiter.used(visit.address)
    return step


# ---- the second step


def _browser_keys(response: Response, visit: Visit, keys: tuple[str, str]) -> schemas.Keys:
    """At the portal, the renewal key goes into a cookie that no script can read.

    On the home network it cannot: every app there shares the server's host name, and a browser
    would send the cookie to each of them. The page keeps the key itself then.
    """
    access, renewal = keys
    if visit.via_portal:
        response.set_cookie(
            RENEWAL_COOKIE, renewal, max_age=sessions.SESSION_DAYS * 86400,
            path="/", secure=True, httponly=True, samesite="strict",
        )  # fmt: skip
        renewal = ""
    return schemas.Keys(access=access, renewal=renewal, seconds=sessions.ACCESS_SECONDS)


def _forget_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path="/", secure=True, httponly=True, samesite="strict")


@router.post("/login/code")
def second_step(
    body: schemas.SecondStep, visit: CurrentVisit, response: Response
) -> schemas.SignedIn:
    ticket = sessions.read_ticket(body.ticket, "code", "setup")
    user, codes = ticket["sub"], []
    with database() as db:
        if ticket["mark"] != _password_mark(db, user):
            raise NotLoggedIn("This took too long. Start again.")
        is_right = (
            _set_up(db, ticket, body.code, visit)
            if ticket["step"] == "setup"
            else two_step.check(db, user, body.code, visit)
        )
    if not is_right:
        raise Forbidden("That code is not right. Codes change every 30 seconds.")
    with database() as db:
        if ticket["step"] == "setup":
            codes = two_step.new_recovery_codes(db, user)
        terminal = ticket["terminal"]
        if terminal:
            visit = Visit(visit.address, terminal, visit.via_portal)
        record(db, user, visit, f"Signed in with {ticket['how']} and a code")
        if terminal:
            return schemas.SignedIn(user=user, token=sessions.open_terminal(db, user, visit))
        keys = sessions.open_browser(db, user, visit)
    return schemas.SignedIn(
        user=user, keys=_browser_keys(response, visit, keys), recovery_codes=codes
    )


def _set_up(db: Connection, ticket: dict[str, Any], typed: str, visit: Visit) -> bool:
    user = ticket["sub"]
    if two_step.is_set_up(db, user):
        raise NotLoggedIn("The second step is already set up. Sign in again.")
    return two_step.first_code(db, user, ticket["key_id"], typed, visit)


@router.post("/session/renew", dependencies=[FromOurPages])
def renew(
    body: schemas.Renewal, visit: CurrentVisit, response: Response, cookie: RenewalCookie = ""
) -> schemas.Keys:
    """The next access key. An empty one means that nobody is signed in."""
    key = cookie if visit.via_portal else body.renewal
    if not key:
        return schemas.Keys(access="")
    try:
        return _browser_keys(response, visit, sessions.renew(key, visit))
    except NotLoggedIn:
        if not visit.via_portal:
            raise
        _forget_cookie(response, RENEWAL_COOKIE)
        return schemas.Keys(access="")


@router.post("/session/confirm")
def confirm(body: schemas.Code, user: CurrentUser, visit: CurrentVisit) -> schemas.Ok:
    """A fresh code, for the changes that need one."""
    with database() as db:
        is_right = two_step.check(db, user["name"], body.code, visit)
        if is_right:
            sessions.confirm(db, user["session"])
    if not is_right:
        raise Forbidden("That code is not right. Codes change every 30 seconds.")
    return schemas.Ok()


@router.post("/logout")
def logout(user: CurrentUser, visit: CurrentVisit, response: Response) -> schemas.Ok:
    with database() as db:
        db.execute("DELETE FROM sessions WHERE id=?", (user["session"],))
        record(db, user["name"], visit, "Signed out")
    if visit.via_portal:
        _forget_cookie(response, RENEWAL_COOKIE)
    return schemas.Ok()


@router.get("/me")
def me(user: Caller, max_upload: UploadLimit) -> schemas.Me:
    with database() as db:
        rows = db.execute(
            "SELECT t.slug, t.name, t.status, m.role FROM members m "
            "JOIN tenants t ON t.slug=m.tenant WHERE m.user=? ORDER BY m.rowid",
            (user["name"],),
        ).fetchall()
    only = user.get("only_tenant")
    memberships = [
        schemas.Membership.model_validate(row) for row in rows if only in (None, row["slug"])
    ]
    return schemas.Me(
        user=user["name"], admin=user["admin"], max_upload=max_upload, tenants=memberships
    )


# ---- GitHub and Google


@router.post("/oauth/{provider}/start", dependencies=[FromOurPages])
def start_oauth(
    provider: schemas.Provider,
    body: schemas.OAuthStart,
    visit: CurrentVisit,
    response: Response,
    authorization: Annotated[str, Header()] = "",
) -> schemas.WebAddress:
    if not visit.via_portal:
        raise ApiError(f"This only works at {settings.portal_url or 'a public address'}.")
    user = session = None
    if body.connect:
        person = sessions.find(bearer_token(authorization))
        if not person["session"]:
            raise Forbidden("Sign in to connect an account.")
        if not sessions.is_confirmed(person):
            raise NeedsCode
        user, session = person["name"], person["session"]
    url, secret = oauth.attempts.start(provider, user, session)
    # "lax", because the browser comes back from another website.
    response.set_cookie(
        OAUTH_COOKIE, secret, max_age=oauth.LIFETIME,
        path="/", secure=True, httponly=True, samesite="lax",
    )  # fmt: skip
    return schemas.WebAddress(url=url)


@router.get("/oauth/{provider}/callback", include_in_schema=False)
def oauth_callback(
    provider: schemas.Provider, state: str = "", code: str = "", cookie: OAuthCookie = ""
) -> RedirectResponse:
    """GitHub or Google sends the browser here. The dashboard then asks what came of it."""
    oauth.attempts.come_back(provider, cookie, state, code)
    return RedirectResponse(f"{settings.portal_url}/#/connected", status_code=303)


@router.post("/oauth/finish", dependencies=[FromOurPages])
def finish_oauth(
    visit: CurrentVisit, response: Response, cookie: OAuthCookie = ""
) -> schemas.SignInStep:
    _forget_cookie(response, OAUTH_COOKIE)
    attempt, identity = oauth.attempts.finish(cookie)
    label = oauth.PROVIDERS[identity.provider].label
    with database() as db:
        owner = oauth.owner_of(db, identity)
        if attempt.user:
            if not attempt.session or not sessions.exists(db, attempt.session):
                raise NotLoggedIn("Your session has ended. Sign in again.")
            if owner and owner != attempt.user:
                raise Conflict(f"This {label} account belongs to another user here.")
            oauth.connect(db, attempt.user, identity)
            text = f"Connected {label} as {identity.name}"
            record(db, attempt.user, visit, text, serious=True)
            return schemas.SignInStep(step="connected", account=f"{label} as {identity.name}")
        if owner:
            return _next_step(db, owner, label)
        ticket = sessions.make_ticket("signup", "-", how=label, identity=identity.__dict__)
        suggestion = _free_username(db, identity.name)
    return schemas.SignInStep(
        step="signup", ticket=ticket, suggestion=suggestion, account=f"{label} as {identity.name}"
    )


def _free_username(db: Connection, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.split("@")[0].lower()).strip("-")[:36]
    if not tenants.NAME.fullmatch(base):
        return ""
    return base if not tenants.user_exists(db, base) else f"{base}-{secrets.randbelow(90) + 10}"


# ---- ch login: the terminal asks for a code, a signed-in browser approves it


@router.post("/device")
def start_device_login(body: schemas.DeviceStart, visit: CurrentVisit) -> schemas.DeviceCode:
    code, secret = login_requests.start(clean(body.host) or "unknown", visit.address)
    return schemas.DeviceCode(code=code, secret=secret)


@router.post("/device/poll")
def poll_device_login(body: schemas.DevicePoll, visit: CurrentVisit) -> schemas.DevicePollResult:
    approved = login_requests.poll(body.secret)
    if not approved or not approved.user:
        return schemas.DevicePollResult(pending=True)
    terminal = Visit(visit.address, approved.host)
    with database() as db:
        if not tenants.user_exists(db, approved.user):
            raise NotLoggedIn("That account no longer exists.")
        token = sessions.open_terminal(db, approved.user, terminal)
        record(db, approved.user, terminal, "Signed in a terminal", serious=True)
    return schemas.DevicePollResult(token=token, user=approved.user)


@router.get("/device/{code}")
def show_device_login(code: str, _: CurrentUser) -> schemas.DeviceInfo:
    request = login_requests.find(code)
    return schemas.DeviceInfo(host=request.host, ip=request.address)


@router.post("/device/{code}/approve")
def approve_device_login(code: str, user: ConfirmedUser) -> schemas.Ok:
    login_requests.approve(code, user["name"])
    return schemas.Ok()
