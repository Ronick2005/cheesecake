"""Passwords, tokens and limits on guessing."""

import hashlib
import hmac
import secrets
import threading
import time

from .database import database
from .errors import TooManyRequests

DAY = 86400
_hash_slots = threading.Semaphore(3)  # hashing is slow on purpose, so keep it from piling up


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    with _hash_slots:
        digest = hashlib.scrypt(password.encode()[:1024], salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


# Checked when a username does not exist, so the answer takes equally long.
DUMMY_HASH = hash_password(secrets.token_hex(8))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_token(user: str, days: int) -> str:
    """Only the hash is stored, so a stolen database holds no usable tokens."""
    token, now = "lab_" + secrets.token_urlsafe(32), int(time.time())
    with database() as db:
        db.execute("DELETE FROM tokens WHERE expires<?", (now,))
        db.execute(
            "INSERT INTO tokens(hash,expires,user) VALUES(?,?,?)",
            (token_hash(token), now + days * DAY, user),
        )
    return token


class LoginLimiter:
    """Slows down password guessing, from one address or from many."""

    WINDOW = 300
    PER_PAIR, PER_ADDRESS, PER_NAME = 5, 20, 50

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures: list[tuple[float, str, str]] = []

    def check(self, address: str, name: str) -> None:
        with self._lock:
            since = time.time() - self.WINDOW
            self._failures = [f for f in self._failures if f[0] > since]
            from_address = [f for f in self._failures if f[1] == address]
            if (
                sum(f[2] == name for f in from_address) >= self.PER_PAIR
                or len(from_address) >= self.PER_ADDRESS
                or sum(f[2] == name for f in self._failures) >= self.PER_NAME
            ):
                raise TooManyRequests("Too many failed logins. Wait five minutes.")

    def failed(self, address: str, name: str) -> None:
        with self._lock:
            self._failures.append((time.time(), address, name))


class SignupLimiter:
    """New accounts per address and hour."""

    WINDOW = 3600

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._recent: list[tuple[float, str]] = []

    def check(self, address: str, most: int) -> None:
        with self._lock:
            since = time.time() - self.WINDOW
            self._recent = [r for r in self._recent if r[0] > since]
            if sum(r[1] == address for r in self._recent) >= most:
                raise TooManyRequests(
                    "Too many new accounts from this address. Try again in an hour."
                )

    def used(self, address: str) -> None:
        with self._lock:
            self._recent.append((time.time(), address))


login_limiter = LoginLimiter()
signup_limiter = SignupLimiter()
