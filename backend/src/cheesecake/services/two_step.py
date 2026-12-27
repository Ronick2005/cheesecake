"""The second step: codes from an authenticator app (RFC 6238), and recovery codes."""

import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import quote

from ..config import settings
from ..database import Connection, value
from ..keys import derive
from ..security import code_limiter
from .audit import Visit, record

PERIOD = 30
RECOVERY_CODES = 10
ALPHABET = "BCDFGHJKMNPQRSTVWXYZ23456789"  # no vowels or look-alikes


def new_key_id() -> str:
    return secrets.token_hex(16)


def _secret(user: str, key_id: str) -> bytes:
    return derive("two-step", user, key_id)[:20]


def secret_text(user: str, key_id: str) -> str:
    return base64.b32encode(_secret(user, key_id)).decode()


def setup_address(user: str, key_id: str) -> str:
    """What the QR code holds."""
    place = quote(settings.portal_host or "Cheesecake", safe="")
    secret = secret_text(user, key_id)
    return f"otpauth://totp/{place}:{quote(user)}?secret={secret}&issuer={place}"


def code_at(secret: bytes, step: int) -> str:
    digest = hmac.new(secret, step.to_bytes(8, "big"), hashlib.sha1).digest()
    start = digest[-1] & 15
    number = int.from_bytes(digest[start : start + 4], "big") & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def matching_step(user: str, key_id: str, code: str, after: int = 0) -> int | None:
    """The moment this code belongs to. Codes from before or at `after` are used up."""
    secret, now = _secret(user, key_id), int(time.time()) // PERIOD
    found = None
    for step in (now - 1, now, now + 1):  # clocks are never quite equal
        if hmac.compare_digest(code_at(secret, step).encode(), code.encode()) and step > after:
            found = step
    return found


def _recovery_hash(user: str, code: str) -> str:
    return derive("recovery", user, code).hex()


def is_set_up(db: Connection, user: str) -> bool:
    return bool(value(db, "SELECT 1 FROM two_step WHERE user=?", user))


def recovery_left(db: Connection, user: str) -> int:
    return int(value(db, "SELECT count(*) FROM recovery_codes WHERE user=?", user))


def set_up(db: Connection, user: str, key_id: str, step: int) -> None:
    db.execute(
        "INSERT OR REPLACE INTO two_step(user,key_id,last,created) VALUES(?,?,?,?)",
        (user, key_id, step, int(time.time())),
    )


def new_recovery_codes(db: Connection, user: str) -> list[str]:
    """Replaces the old ones. This is the only time they can be shown."""
    raw = ["".join(secrets.choice(ALPHABET) for _ in range(10)) for _ in range(RECOVERY_CODES)]
    db.execute("DELETE FROM recovery_codes WHERE user=?", (user,))
    db.executemany(
        "INSERT INTO recovery_codes VALUES(?,?)", [(user, _recovery_hash(user, c)) for c in raw]
    )
    return [f"{c[:5]}-{c[5:]}" for c in raw]


def remove(db: Connection, user: str) -> None:
    db.execute("DELETE FROM two_step WHERE user=?", (user,))
    db.execute("DELETE FROM recovery_codes WHERE user=?", (user,))


def first_code(db: Connection, user: str, key_id: str, typed: str, visit: Visit) -> bool:
    """Proof that the new app works. Only then does it replace what was there."""
    code_limiter.check(visit.address, user)
    step = matching_step(user, key_id, "".join(typed.split()))
    if not step:
        code_limiter.failed(visit.address, user)
        return False
    set_up(db, user, key_id, step)
    return True


def check(db: Connection, user: str, typed: str, visit: Visit) -> bool:
    """Accepts a current code or an unused recovery code, each of them once.

    Call this inside a transaction that is kept even when the answer is no: it writes to the log.
    """
    code_limiter.check(visit.address, user)
    code = "".join(typed.split()).replace("-", "").upper()
    row = db.execute("SELECT key_id, last FROM two_step WHERE user=?", (user,)).fetchone()
    if row and len(code) == 6 and code.isdigit() and code.isascii():
        step = matching_step(user, row["key_id"], code, row["last"])
        # The condition on last decides when the same code arrives twice at the same time.
        if (
            step
            and db.execute(
                "UPDATE two_step SET last=? WHERE user=? AND last<?", (step, user, step)
            ).rowcount
        ):
            return True
    elif row and len(code) == 10:
        used = db.execute(
            "DELETE FROM recovery_codes WHERE user=? AND hash=?", (user, _recovery_hash(user, code))
        ).rowcount
        if used:
            left = recovery_left(db, user)
            record(db, user, visit, f"Used a recovery code, {left} left", serious=True)
            return True
    code_limiter.failed(visit.address, user)
    record(db, user, visit, "Wrong code for the second step", serious=True)
    return False
