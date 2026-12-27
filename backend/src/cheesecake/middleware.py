"""Headers on every response, a limit on request bodies, and the access log."""

import logging

from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import MEGABYTE
from .dependencies import is_via_portal, visitor_address
from .errors import TooLarge

log = logging.getLogger("cheesecake.access")

CONTENT_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)
HEADERS = {
    "Content-Security-Policy": CONTENT_POLICY,
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
}


class ResponseHeaders:
    """Plain ASGI, because Starlette's BaseHTTPMiddleware gets in the way of streams."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        connection = HTTPConnection(scope)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(HEADERS)
                hashed_name = scope["path"].startswith("/assets/") and message["status"] == 200
                headers["Cache-Control"] = (
                    "public, max-age=31536000, immutable" if hashed_name else "no-store"
                )
                if is_via_portal(connection):
                    headers["Strict-Transport-Security"] = "max-age=31536000"
                log.info(
                    "%s %s %s %s",
                    visitor_address(connection), scope["method"], scope["path"], message["status"],
                )  # fmt: skip
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodyLimit:
    """Refuse large requests. Uploads go to /deploy, which has its own limit."""

    def __init__(self, app: ASGIApp, limit: int = MEGABYTE) -> None:
        self.app = app
        self.limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        is_upload = scope["type"] == "http" and scope["path"].endswith("/deploy")
        if scope["type"] != "http" or (is_upload and scope["path"].startswith("/api/apps/")):
            await self.app(scope, receive, send)
            return
        length = HTTPConnection(scope).headers.get("content-length", "0")
        if not length.isdigit() or int(length) > self.limit:
            refusal = JSONResponse({"error": "Request too large."}, status_code=413)
            await refusal(scope, receive, send)
            return
        received = 0

        async def receive_limited() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.limit:
                raise TooLarge("Request too large.")
            return message

        await self.app(scope, receive_limited, send)
