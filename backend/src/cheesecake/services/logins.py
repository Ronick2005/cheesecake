"""Signing in a terminal: ch shows a code, and a signed-in browser approves it."""

import hmac
import secrets
import threading
import time
from dataclasses import dataclass

from ..errors import NotFound, TooManyRequests
from ..security import token_hash

LIFETIME = 600
MOST = 200
ALPHABET = "BCDFGHJKLMNPQRSTVWXZ23456789"  # no vowels or look-alikes


@dataclass
class LoginRequest:
    secret_hash: str
    expires: float
    host: str
    address: str
    user: str | None = None


class LoginRequests:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: dict[str, LoginRequest] = {}

    def start(self, host: str, address: str) -> tuple[str, str]:
        """Returns (code to show, secret to poll with)."""
        raw = "".join(secrets.choice(ALPHABET) for _ in range(8))
        code, secret, now = f"{raw[:4]}-{raw[4:]}", secrets.token_urlsafe(32), time.time()
        with self._lock:
            self._requests = {c: r for c, r in self._requests.items() if r.expires > now}
            if len(self._requests) >= MOST:
                raise TooManyRequests("Too many login requests. Try again in a few minutes.")
            request = LoginRequest(token_hash(secret), now + LIFETIME, host, address)
            self._requests[code] = request
        return code, secret

    def clear(self) -> None:
        with self._lock:
            self._requests = {}

    def find(self, code: str) -> LoginRequest:
        request = self._requests.get(code.upper())
        if not request or request.expires < time.time() or request.user:
            raise NotFound("This login request has expired. Run ch login again.")
        return request

    def approve(self, code: str, user: str) -> None:
        with self._lock:
            self.find(code).user = user

    def poll(self, secret: str) -> LoginRequest | None:
        """The request once a user has approved it, one time. None while waiting."""
        wanted = token_hash(secret)
        with self._lock:
            for code, request in self._requests.items():
                if hmac.compare_digest(request.secret_hash, wanted):
                    if request.expires < time.time():
                        break
                    if request.user:
                        del self._requests[code]
                        return request
                    return None
        raise NotFound("This login request has expired. Run ch login again.")


login_requests = LoginRequests()
