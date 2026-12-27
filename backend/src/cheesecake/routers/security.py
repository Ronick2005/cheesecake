"""The security part of the Account page: password, second step, sessions, tokens and the log."""

from fastapi import APIRouter

from .. import schemas
from ..database import database, value
from ..dependencies import ConfirmedUser, CurrentUser, CurrentVisit
from ..errors import ApiError, Conflict, Forbidden, NotFound
from ..security import NO_PASSWORD, verify_password
from ..services import audit, oauth, sessions, tenants, two_step

router = APIRouter(prefix="/api", tags=["security"])

MAX_TOKENS = 20


@router.get("/security")
def show_security(user: CurrentUser) -> schemas.Security:
    name = user["name"]
    with database() as db:
        password = value(db, "SELECT pw FROM users WHERE name=?", name)
        since = value(db, "SELECT created FROM two_step WHERE user=?", name)
        left = two_step.recovery_left(db, name)
        connected = db.execute(
            "SELECT provider, name, created FROM identities WHERE user=? ORDER BY provider", (name,)
        ).fetchall()
        open_sessions = db.execute(
            "SELECT id, kind, device, address, created, used, id=? AS current FROM sessions "
            "WHERE user=? ORDER BY current DESC, used DESC",
            (user["session"], name),
        ).fetchall()
        tokens = db.execute(
            "SELECT * FROM api_tokens WHERE user=? ORDER BY id DESC", (name,)
        ).fetchall()
    return schemas.Security.model_validate(
        {
            "has_password": password != NO_PASSWORD,
            "two_step_since": since or 0,
            "recovery_left": left,
            "connected": connected,
            "sessions": open_sessions,
            "tokens": tokens,
            "events": audit.events(name, most=30),
        }
    )


@router.post("/passwd")
def change_password(
    body: schemas.PasswordChange, user: ConfirmedUser, visit: CurrentVisit
) -> schemas.Ok:
    """Ends every other session and token. Someone without a password gets one."""
    with database() as db:
        stored = value(db, "SELECT pw FROM users WHERE name=?", user["name"])
    if stored != NO_PASSWORD and not verify_password(body.old, stored):
        raise Forbidden("The current password is wrong.")
    tenants.set_password(user["name"], body.new, keep=user["session"])
    with database() as db:
        text = "Changed the password, and signed out everywhere else"
        audit.record(db, user["name"], visit, text, serious=True)
    return schemas.Ok()


# ---- the second step


@router.post("/two-step/start")
def start_two_step(user: ConfirmedUser) -> schemas.SignInStep:
    """A new authenticator app. The old one works until the first code from the new one."""
    name, key_id = user["name"], two_step.new_key_id()
    return schemas.SignInStep(
        step="setup",
        ticket=sessions.make_ticket("replace", name, key_id=key_id),
        secret=two_step.secret_text(name, key_id),
        address=two_step.setup_address(name, key_id),
    )


@router.post("/two-step")
def replace_two_step(
    body: schemas.SecondStep, user: ConfirmedUser, visit: CurrentVisit
) -> schemas.RecoveryCodes:
    ticket = sessions.read_ticket(body.ticket, "replace")
    if ticket["sub"] != user["name"]:
        raise Forbidden("This belongs to another account.")
    with database() as db:
        is_right = two_step.first_code(db, user["name"], ticket["key_id"], body.code, visit)
    if not is_right:
        raise Forbidden("That code is not right. Codes change every 30 seconds.")
    with database() as db:
        codes = two_step.new_recovery_codes(db, user["name"])
        audit.record(db, user["name"], visit, "Changed the authenticator app", serious=True)
    return schemas.RecoveryCodes(codes=codes)


@router.post("/recovery-codes")
def new_recovery_codes(user: ConfirmedUser, visit: CurrentVisit) -> schemas.RecoveryCodes:
    with database() as db:
        codes = two_step.new_recovery_codes(db, user["name"])
        audit.record(db, user["name"], visit, "Made new recovery codes", serious=True)
    return schemas.RecoveryCodes(codes=codes)


# ---- GitHub and Google


@router.delete("/connected/{provider}")
def disconnect_account(
    provider: schemas.Provider, user: ConfirmedUser, visit: CurrentVisit
) -> schemas.Ok:
    name = user["name"]
    with database() as db:
        password = value(db, "SELECT pw FROM users WHERE name=?", name)
        others = value(
            db, "SELECT count(*) FROM identities WHERE user=? AND provider<>?", name, provider
        )
        if password == NO_PASSWORD and not others:
            raise Conflict("Set a password first, or you could not sign in anymore.")
        db.execute("DELETE FROM identities WHERE user=? AND provider=?", (name, provider))
        text = f"Disconnected {oauth.PROVIDERS[provider].label}"
        audit.record(db, name, visit, text, serious=True)
    return schemas.Ok()


# ---- sessions


@router.delete("/sessions/{session_id}")
def end_session(session_id: str, user: CurrentUser, visit: CurrentVisit) -> schemas.Ok:
    with database() as db:
        row = db.execute(
            "SELECT device FROM sessions WHERE id=? AND user=?", (session_id, user["name"])
        ).fetchone()
        if not row:
            raise NotFound("That session has already ended.")
        db.execute("DELETE FROM sessions WHERE id=?", (session_id,))
        audit.record(db, user["name"], visit, f"Ended the session on {row['device']}")
    return schemas.Ok()


@router.post("/sessions/end-others")
def end_other_sessions(user: CurrentUser, visit: CurrentVisit) -> schemas.Ok:
    with database() as db:
        db.execute("DELETE FROM sessions WHERE user=? AND id<>?", (user["name"], user["session"]))
        audit.record(db, user["name"], visit, "Ended all other sessions")
    return schemas.Ok()


# ---- API tokens


@router.post("/token")
def create_api_token(
    body: schemas.NewApiToken, user: ConfirmedUser, visit: CurrentVisit
) -> schemas.Token:
    name = user["name"]
    # As the token will see it: a server admin's token is not an admin's.
    person = {**user, "admin": 0}
    need = "reader" if body.rights == "read" else "contributor"
    tenant = tenants.membership(person, body.tenant, need)
    with database() as db:
        if value(db, "SELECT count(*) FROM api_tokens WHERE user=?", name) >= MAX_TOKENS:
            raise ApiError(f"You already have {MAX_TOKENS} tokens. Delete one first.")
        label = audit.clean(body.name) or "token"
        token = sessions.create_api_token(db, name, tenant["slug"], label, body.rights, body.days)
        text = f"Made the API token {label} for {tenant['name']}"
        audit.record(db, name, visit, text, serious=True)
    return schemas.Token(token=token)


@router.delete("/tokens/{token_id}")
def delete_api_token(token_id: int, user: CurrentUser, visit: CurrentVisit) -> schemas.Ok:
    with database() as db:
        row = db.execute(
            "SELECT name FROM api_tokens WHERE id=? AND user=?", (token_id, user["name"])
        ).fetchone()
        if not row:
            raise NotFound("That token is already gone.")
        db.execute("DELETE FROM api_tokens WHERE id=?", (token_id,))
        audit.record(db, user["name"], visit, f"Deleted the API token {row['name']}")
    return schemas.Ok()
