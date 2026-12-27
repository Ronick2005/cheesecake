"""Talking to the server. Only the standard library, so ch installs anywhere."""

import json
import ssl
import sys
import urllib.error
import urllib.request
from http.client import HTTPResponse
from typing import IO, Any, Optional
from urllib.parse import quote

from . import __version__
from .settings import Settings, load

TIMEOUT = 120


class Refused(Exception):
    """The server said no."""

    def __init__(self, message: str, needs_code: bool = False) -> None:
        super().__init__(message)
        self.needs_code = needs_code


def _certificates() -> ssl.SSLContext:
    """The system's certificates plus certifi's: Python from python.org on a Mac has none."""
    context = ssl.create_default_context()
    try:
        import certifi

        context.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return context


def _open(
    method: str,
    path: str,
    body: Any,
    headers: dict,
    settings: Settings,
    timeout: Optional[int],
) -> HTTPResponse:
    # Cloudflare turns away Python's default User-Agent.
    headers = {**headers, "User-Agent": f"cheesecake-ch/{__version__}"}
    if settings.token:
        headers["Authorization"] = f"Bearer {settings.token}"
    if settings.tenant:
        headers["X-Tenant"] = settings.tenant
    address = settings.server + quote(path, safe="/?&=%")
    request = urllib.request.Request(address, data=body, headers=headers, method=method)
    context = _certificates() if request.type == "https" else None
    try:
        response: HTTPResponse = urllib.request.urlopen(request, timeout=timeout, context=context)
        return response
    except urllib.error.HTTPError as e:
        raise _explain(e, settings.server) from None
    except OSError as e:  # includes URLError
        sys.exit(f"Cannot reach {settings.server}: {getattr(e, 'reason', e)}")


def _explain(error: urllib.error.HTTPError, server: str) -> Refused:
    try:
        answer = json.loads(error.read())
        return Refused(str(answer["error"]), bool(answer.get("needs_code")))
    except Exception:
        hint = " The server may be off or restarting." if error.code >= 500 else ""
        return Refused(f"{server} returned {error.code}.{hint}")


def call(method: str, path: str, data: Any = None, settings: Optional[Settings] = None) -> Any:
    """Send JSON, get JSON. Ends the program with a message if the server refuses.

    Risky changes need a fresh code, so this may ask for one and try again."""
    try:
        return _call(method, path, data, settings)
    except Refused as refusal:
        if not refusal.needs_code:
            raise
        print(
            "This change needs a code from your authenticator app. Code: ", end="", file=sys.stderr
        )
        sys.stderr.flush()
        try:
            code = input()
        except EOFError:  # nobody is there to type it
            raise refusal from None
    _call("POST", "/api/session/confirm", {"code": code}, settings)
    return _call(method, path, data, settings)


def _call(method: str, path: str, data: Any, settings: Optional[Settings]) -> Any:
    headers, body = {}, None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()
    elif method == "POST":
        body = b""
    with _open(method, path, body, headers, settings or load(), TIMEOUT) as response:
        return json.loads(response.read())


def upload(path: str, file: IO[bytes], size: int) -> HTTPResponse:
    """Returns the open response, because deployments report progress while they run."""
    headers = {"Content-Type": "application/gzip", "Content-Length": str(size)}
    return _open("POST", path, file, headers, load(), None)


def stream(path: str) -> HTTPResponse:
    return _open("GET", path, None, {}, load(), None)
