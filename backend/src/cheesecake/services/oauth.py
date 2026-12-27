"""Signing in with GitHub or Google: the authorization code flow with PKCE.

A sign-in belongs to the browser that started it. That browser holds a cookie, and the way back is
only accepted together with it. So nobody can send someone a link that signs them in elsewhere, or
that connects a stranger's GitHub to their account.
"""

import base64
import hashlib
import json
import logging
import secrets
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from .. import __version__
from ..config import settings
from ..database import Connection, value
from ..errors import ApiError, Conflict, NotFound, TooManyRequests
from ..security import token_hash

log = logging.getLogger(__name__)
LIFETIME = 600
MOST = 500
TIMEOUT = 15


@dataclass(frozen=True)
class Identity:
    provider: str
    subject: str  # never changes, unlike names and email addresses
    name: str


def _github(profile: dict[str, Any]) -> Identity:
    return Identity("github", str(int(profile["id"])), str(profile["login"]))


def _google(profile: dict[str, Any]) -> Identity:
    return Identity("google", str(profile["sub"]), str(profile.get("email") or "Google account"))


@dataclass(frozen=True)
class Provider:
    label: str
    authorize: str
    token: str
    profile: str
    scope: str
    identify: Callable[[dict[str, Any]], Identity]


PROVIDERS = {
    "github": Provider(
        "GitHub",
        "https://github.com/login/oauth/authorize",
        "https://github.com/login/oauth/access_token",
        "https://api.github.com/user",
        "",  # only what is public anyway
        _github,
    ),
    "google": Provider(
        "Google",
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://openidconnect.googleapis.com/v1/userinfo",
        "openid email",
        _google,
    ),
}


def _keys(name: str) -> tuple[str, str]:
    return {
        "github": (settings.github_client_id, settings.github_client_secret),
        "google": (settings.google_client_id, settings.google_client_secret),
    }.get(name, ("", ""))


def available() -> list[str]:
    """Those with a client ID and secret. They only work at the public address."""
    return [name for name in PROVIDERS if settings.portal_url and all(_keys(name))]


@dataclass
class Attempt:
    provider: str
    state_hash: str
    verifier: str
    expires: float
    user: str | None = None  # set when a signed-in person connects an account
    session: str | None = None
    identity: Identity | None = None
    problem: str = ""


def _redirect_address(provider: str) -> str:
    return f"{settings.portal_url}/api/oauth/{provider}/callback"


def _ask(address: str, headers: dict[str, str], form: dict[str, str] | None = None) -> Any:
    data = urlencode(form).encode() if form else None
    common = {"Accept": "application/json", "User-Agent": f"cheesecake/{__version__}"}
    request = urllib.request.Request(address, data=data, headers={**common, **headers})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
        return json.loads(answer.read(200_000))


def fetch_identity(name: str, code: str, verifier: str) -> Identity:
    """Trade the code for a token, and the token for the profile. The token is then forgotten."""
    provider, (client_id, client_secret) = PROVIDERS[name], _keys(name)
    form = {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "code_verifier": verifier,
        "redirect_uri": _redirect_address(name),
        "grant_type": "authorization_code",
    }
    token = _ask(provider.token, {}, form)["access_token"]
    return provider.identify(_ask(provider.profile, {"Authorization": f"Bearer {token}"}))


class Attempts:
    """Sign-ins that are under way, by the hash of their browser's cookie."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._attempts: dict[str, Attempt] = {}

    def start(self, name: str, user: str | None, session: str | None) -> tuple[str, str]:
        """Returns (address to send the browser to, secret for its cookie)."""
        if name not in available():
            raise NotFound("This server is not set up for that.")
        provider, now = PROVIDERS[name], time.time()
        state, verifier, browser = (secrets.token_urlsafe(32) for _ in range(3))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        with self._lock:
            self._attempts = {k: a for k, a in self._attempts.items() if a.expires > now}
            if len(self._attempts) >= MOST:
                raise TooManyRequests("Too many sign-ins at once. Try again in a few minutes.")
            self._attempts[token_hash(browser)] = Attempt(
                name, token_hash(state), verifier, now + LIFETIME, user, session
            )
        query = {
            "client_id": _keys(name)[0],
            "redirect_uri": _redirect_address(name),
            "response_type": "code",
            "scope": provider.scope,
            "state": state,
            "code_challenge": challenge.decode().rstrip("="),
            "code_challenge_method": "S256",
        }
        return f"{provider.authorize}?{urlencode(query)}", browser

    def come_back(self, name: str, browser: str, state: str, code: str) -> None:
        """The provider sent the browser back. What happened is kept for finish()."""
        with self._lock:
            attempt = self._attempts.get(token_hash(browser))
            if (
                not attempt
                or attempt.provider != name
                or attempt.expires < time.time()
                or not secrets.compare_digest(attempt.state_hash, token_hash(state))
            ):
                return
            attempt.state_hash = ""  # works once
        label = PROVIDERS[name].label
        if not code:
            attempt.problem = f"{label} did not sign you in."
            return
        try:
            attempt.identity = fetch_identity(name, code, attempt.verifier)
        except (OSError, ValueError, KeyError, TypeError) as error:
            # Not the answer itself: it could hold a token.
            log.warning("Signing in with %s failed: %s", label, type(error).__name__)
            attempt.problem = f"{label} could not be reached, or did not accept the sign-in."

    def finish(self, browser: str) -> tuple[Attempt, Identity]:
        with self._lock:
            attempt = self._attempts.pop(token_hash(browser), None)
        if attempt and attempt.problem:
            raise ApiError(attempt.problem)
        if not attempt or not attempt.identity or attempt.expires < time.time():
            raise ApiError("This sign-in has expired. Try again.")
        return attempt, attempt.identity

    def clear(self) -> None:
        with self._lock:
            self._attempts = {}


attempts = Attempts()


def owner_of(db: Connection, identity: Identity) -> str | None:
    owner: str | None = value(
        db,
        "SELECT user FROM identities WHERE provider=? AND subject=?",
        identity.provider,
        identity.subject,
    )
    return owner


def connect(db: Connection, user: str, identity: Identity) -> None:
    """Only for someone who is signed in or signing up. An equal email address proves nothing."""
    owner = owner_of(db, identity)
    if owner and owner != user:
        raise Conflict("That account already belongs to someone here. Sign in with it instead.")
    db.execute(
        "INSERT OR REPLACE INTO identities(provider,subject,user,name,created) VALUES(?,?,?,?,?)",
        (identity.provider, identity.subject, user, identity.name, int(time.time())),
    )
