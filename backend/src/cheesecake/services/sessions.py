"""Who is signed in, and the keys that prove it.

A browser holds two keys. The access key is a JWT that is good for ten minutes and lives in the
page's memory. The renewal key gets the next one, and changes every time it is used. If an old
renewal key shows up again, someone copied it: the session ends for both sides.

A JWT alone could not be taken back, so every request also looks up its session here. Ending a
session therefore works at once. What someone may do always comes from the database, never from the
JWT.

A terminal holds one random token, because ch is started anew for every command. Scripts use API
tokens, which are limited to one tenant.
"""

import hmac
import secrets
import time
from typing import Any

import jwt

from ..database import Connection, Row, database, value
from ..errors import NotLoggedIn
from ..keys import derive
from ..security import DAY, token_hash
from .audit import Visit, record

ACCESS_SECONDS = 600
TICKET_SECONDS = 600
SESSION_DAYS = 30
IDLE_DAYS = 7  # browsers that do not come back
CONFIRMED_SECONDS = 600  # how long one code is enough for changes to the account
GRACE_SECONDS = 60  # a second tab, or an answer that got lost
TERMINAL, SCRIPT = "cht_", "chk_"
RIGHTS_RANK = {"read": 1, "deploy": 2, "manage": 3}  # as in tenants.RANK
ENDED = "Not logged in, or the login has expired. Run: ch login"


# ---- signed statements (JWT)


def _sign(audience: str, seconds: int, **claims: Any) -> str:
    now = int(time.time())
    body = {**claims, "iss": "cheesecake", "aud": audience, "iat": now, "exp": now + seconds}
    return jwt.encode(body, derive("jwt", audience), algorithm="HS256")


def _read(audience: str, token: str) -> dict[str, Any] | None:
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            derive("jwt", audience),
            algorithms=["HS256"],
            audience=audience,
            issuer="cheesecake",
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.InvalidTokenError:
        return None
    return claims


def make_ticket(step: str, user: str, **claims: Any) -> str:
    """Proof of the first step, to hand in with the second."""
    return _sign("ticket", TICKET_SECONDS, sub=user, step=step, **claims)


def read_ticket(ticket: str, *steps: str) -> dict[str, Any]:
    claims = _read("ticket", ticket)
    if not claims or claims["step"] not in steps:
        raise NotLoggedIn("This took too long. Start again.")
    return claims


# ---- browsers


def _renewal_key(session: Row, turn: int) -> str:
    """Made from the server's key, so the database does not hold it. The same turn gives the same
    key, so an answer that got lost can be given again."""
    return f"{session['id']}.{turn}." + derive("renew", session["salt"], str(turn)).hex()


def _access_key(session: Row) -> str:
    return _sign("access", ACCESS_SECONDS, sub=session["user"], sid=session["id"])


def _insert(db: Connection, user: str, kind: str, visit: Visit, hashed: str | None) -> Row:
    now = int(time.time())
    session: Row = {
        "id": secrets.token_hex(16), "user": user, "kind": kind,
        "device": visit.device, "address": visit.address, "created": now, "used": now,
        "expires": now + SESSION_DAYS * DAY, "confirmed": now, "hash": hashed,
        "salt": secrets.token_hex(16), "turn": 1, "turned": now,
    }  # fmt: skip
    marks = ",".join("?" * len(session))
    columns = ",".join(session)
    db.execute(f"INSERT INTO sessions({columns}) VALUES({marks})", tuple(session.values()))
    return session


def open_browser(db: Connection, user: str, visit: Visit) -> tuple[str, str]:
    """Returns (access key, renewal key)."""
    session = _insert(db, user, "browser", visit, None)
    return _access_key(session), _renewal_key(session, 1)


def renew(key: str, visit: Visit) -> tuple[str, str]:
    """The next access and renewal key."""
    session_id, _, rest = key.partition(".")
    turn_text, _, _ = rest.partition(".")
    turn = int(turn_text) if turn_text.isascii() and turn_text.isdigit() else 0
    now = int(time.time())
    with database() as db:
        db.execute("BEGIN IMMEDIATE")  # two tabs may ask at the same moment
        session = db.execute(
            "SELECT * FROM sessions WHERE id=? AND kind='browser' AND expires>? AND used>?",
            (session_id, now, now - IDLE_DAYS * DAY),
        ).fetchone()
        if session and hmac.compare_digest(_renewal_key(session, turn).encode(), key.encode()):
            current = session["turn"]
            if turn == current:
                db.execute(
                    "UPDATE sessions SET turn=?, turned=?, used=?, address=? WHERE id=?",
                    (current + 1, now, now, visit.address, session_id),
                )
                return _access_key(session), _renewal_key(session, current + 1)
            if turn == current - 1 and now - session["turned"] <= GRACE_SECONDS:
                return _access_key(session), _renewal_key(session, current)
            db.execute("DELETE FROM sessions WHERE id=?", (session_id,))
            text = "An old key was used again, so the session was ended"
            record(db, session["user"], visit, text, serious=True)
    raise NotLoggedIn("Your session has ended. Sign in again.")


# ---- terminals and scripts


def open_terminal(db: Connection, user: str, visit: Visit) -> str:
    token = TERMINAL + secrets.token_urlsafe(32)
    _insert(db, user, "terminal", visit, token_hash(token))
    return token


def create_api_token(
    db: Connection, user: str, tenant: str, name: str, rights: str, days: int
) -> str:
    token, now = SCRIPT + secrets.token_urlsafe(32), int(time.time())
    db.execute(
        "INSERT INTO api_tokens(hash,user,tenant,name,rights,created,expires) "
        "VALUES(?,?,?,?,?,?,?)",
        (token_hash(token), user, tenant, name, rights, now, now + days * DAY),
    )
    return token


# ---- requests


def _find_script(db: Connection, token: str, now: int) -> Row | None:
    row = db.execute(
        "SELECT id, user, tenant, rights, used FROM api_tokens WHERE hash=? AND expires>?",
        (token_hash(token), now),
    ).fetchone()
    if not row:
        return None
    if now - (row["used"] or 0) > 300:
        db.execute("UPDATE api_tokens SET used=? WHERE id=?", (now, row["id"]))
    # Never an admin, whoever made it.
    limits = {"only_tenant": row["tenant"], "most": RIGHTS_RANK[row["rights"]]}
    return {"name": row["user"], "admin": 0, "session": None, "confirmed": 0, **limits}


def find(token: str) -> Row:
    """The person or script behind a token. `session` is None for scripts."""
    now = int(time.time())
    with database() as db:
        if token.startswith(SCRIPT):
            script = _find_script(db, token, now)
            if script:
                return script
            raise NotLoggedIn(ENDED)
        if token.startswith(TERMINAL):
            which, key = "s.kind='terminal' AND s.hash=?", token_hash(token)
        else:
            claims = _read("access", token)
            if not claims:
                raise NotLoggedIn(ENDED)
            which, key = "s.kind='browser' AND s.id=?", str(claims.get("sid"))
        row = db.execute(
            "SELECT s.id, s.user, s.used, s.confirmed, u.admin FROM sessions s "  # noqa: S608
            f"JOIN users u ON u.name=s.user WHERE {which} AND s.expires>?",
            (key, now),
        ).fetchone()
        if not row:
            raise NotLoggedIn(ENDED)
        if now - row["used"] > 300:
            db.execute("UPDATE sessions SET used=? WHERE id=?", (now, row["id"]))
    return {
        "name": row["user"], "admin": row["admin"],
        "session": row["id"], "confirmed": row["confirmed"],
    }  # fmt: skip


def is_confirmed(user: Row) -> bool:
    return bool(time.time() - user["confirmed"] < CONFIRMED_SECONDS)


def confirm(db: Connection, session_id: str) -> None:
    db.execute("UPDATE sessions SET confirmed=? WHERE id=?", (int(time.time()), session_id))


def end_all(db: Connection, user: str, but: str | None = None) -> None:
    """Sessions and API tokens. `but` is a session that may stay."""
    db.execute("DELETE FROM sessions WHERE user=? AND id IS NOT ?", (user, but))
    db.execute("DELETE FROM api_tokens WHERE user=?", (user,))
    db.execute("DELETE FROM tokens WHERE user=?", (user,))  # logins from before version 2.2


def exists(db: Connection, session_id: str) -> bool:
    now = int(time.time())
    return bool(value(db, "SELECT 1 FROM sessions WHERE id=? AND expires>?", session_id, now))


def forget_old() -> None:
    now = int(time.time())
    with database() as db:
        db.execute(
            "DELETE FROM sessions WHERE expires<? OR (kind='browser' AND used<?)",
            (now, now - IDLE_DAYS * DAY),
        )
        db.execute("DELETE FROM api_tokens WHERE expires<?", (now,))
        db.execute("DELETE FROM tokens WHERE expires<?", (now,))
