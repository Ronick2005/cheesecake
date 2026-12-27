"""Errors that are safe to show to people, and how they are sent."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

log = logging.getLogger(__name__)


class ApiError(Exception):
    """A problem worth explaining to the person who made the request."""

    status = 400

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status or self.status


class NotLoggedIn(ApiError):
    status = 401


class Forbidden(ApiError):
    status = 403


class NeedsCode(Forbidden):
    """The person is signed in, but has to type a code before this change."""

    def __init__(self) -> None:
        super().__init__("Confirm that it is you with a code from your authenticator app.")


class NotFound(ApiError):
    status = 404


class Conflict(ApiError):
    status = 409


class TooLarge(ApiError):
    status = 413


class TooManyRequests(ApiError):
    status = 429


def _reply(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def describe_validation(error: RequestValidationError) -> str:
    """Turn pydantic's first complaint into one plain sentence."""
    first = error.errors()[0]
    message = str(first["msg"]).removeprefix("Value error, ")
    if first["type"] == "value_error":
        return message
    if first["loc"] == ("body",) and first["type"] in ("model_attributes_type", "missing"):
        return "Send a JSON object, with the header Content-Type: application/json."
    field = ".".join(str(part) for part in first["loc"][1:])
    return f"{field}: {message}"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(_: Request, error: ApiError) -> JSONResponse:
        if isinstance(error, NeedsCode):
            body = {"error": str(error), "needs_code": True}
            return JSONResponse(body, status_code=error.status)
        return _reply(error.status, str(error))

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        return _reply(400, describe_validation(error))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException) -> JSONResponse:
        return _reply(error.status_code, str(error.detail))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        log.error("%s %s failed", request.method, request.url.path, exc_info=error)
        return _reply(500, "Internal server error, see: journalctl -u cheesecake")
