"""Passwords, hashes and limits on guessing."""

import hashlib
import hmac
import secrets
import threading
import time

from .errors import ApiError, TooManyRequests

DAY = 86400
NO_PASSWORD = "!"  # noqa: S105 - accounts made with GitHub or Google

# What OWASP advises for scrypt with 32 MB: 2**15, 8, 3. Older hashes are renewed at sign-in.
COST = (2**15, 8, 3)
OLD_COST = (2**14, 8, 1)
_hash_slots = threading.Semaphore(3)  # hashing is slow on purpose, so keep it from piling up

COMMON = {
    "1234567890", "12345678910", "0123456789", "qwertyuiop", "password12", "password123",
    "password1234", "passw0rd123", "iloveyou123", "administrator", "welcome123", "changeme123",
    "letmein1234", "qwerty12345", "qwerty123456", "cheesecake", "cheesecake1", "cheesecake123",
}  # fmt: skip


def check_password(password: str, user: str) -> None:
    if len(password) < 10:
        raise ApiError("Passwords need at least 10 characters.")
    plain = password.lower()
    if plain in COMMON or len(set(plain)) < 5 or (user and user in plain and len(plain) < 16):
        raise ApiError(
            "That password is easy to guess. Try a few words that do not belong together."
        )


def _scrypt(password: str, salt: bytes, cost: tuple[int, int, int]) -> str:
    n, r, p = cost
    with _hash_slots:
        return hashlib.scrypt(
            password.encode()[:1024], salt=salt, n=n, r=r, p=p, maxmem=256 * n * r
        ).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return ":".join([salt.hex(), _scrypt(password, salt, COST), *map(str, COST)])


def verify_password(password: str, stored: str) -> bool:
    if stored == NO_PASSWORD:
        stored, password = DUMMY_HASH, secrets.token_hex(16)
    salt, digest, *cost = stored.split(":")
    n, r, p = map(int, cost) if cost else OLD_COST
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt), (n, r, p)), digest)


def is_outdated(stored: str) -> bool:
    return stored != NO_PASSWORD and stored.split(":")[2:] != [str(c) for c in COST]


# Checked when a username does not exist, so the answer takes equally long.
DUMMY_HASH = hash_password(secrets.token_hex(8))


def token_hash(token: str) -> str:
    """For long random tokens. Only the hash is stored."""
    return hashlib.sha256(token.encode()).hexdigest()


class GuessLimiter:
    """Slows down guessing, from one address or from many."""

    def __init__(
        self, message: str, window: int, per_pair: int, per_address: int, per_name: int
    ) -> None:
        self.message, self.window = message, window
        self.per_pair, self.per_address, self.per_name = per_pair, per_address, per_name
        self._lock = threading.Lock()
        self._failures: list[tuple[float, str, str]] = []

    def check(self, address: str, name: str) -> None:
        with self._lock:
            since = time.time() - self.window
            self._failures = [f for f in self._failures if f[0] > since]
            from_address = [f for f in self._failures if f[1] == address]
            if (
                sum(f[2] == name for f in from_address) >= self.per_pair
                or len(from_address) >= self.per_address
                or sum(f[2] == name for f in self._failures) >= self.per_name
            ):
                raise TooManyRequests(self.message)

    def failed(self, address: str, name: str) -> None:
        with self._lock:
            self._failures.append((time.time(), address, name))

    def clear(self) -> None:
        with self._lock:
            self._failures = []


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

    def clear(self) -> None:
        with self._lock:
            self._recent = []


login_limiter = GuessLimiter("Too many failed logins. Wait five minutes.", 300, 5, 20, 50)
# A code has a million possibilities, and three of them are right at any moment.
code_limiter = GuessLimiter("Too many wrong codes. Wait an hour.", 3600, 10, 30, 10)
signup_limiter = SignupLimiter()
