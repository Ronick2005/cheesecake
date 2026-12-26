"""Printing."""

from typing import Any
from urllib.parse import urlparse

from .settings import load


def table(headers: list, rows: list) -> None:
    lines = [headers, *([str(cell) for cell in row] for row in rows)]
    widths = [max(len(line[i]) for line in lines) for i in range(len(headers))]
    for line in lines:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)).rstrip())


def address(app: Any) -> str:
    """Where to open an app: its public address, or its port on the home network."""
    if app.get("url"):
        return str(app["url"])
    server = load().server
    if server.startswith("https://"):
        return f"home network only, port {app['port']}"
    return f"http://{urlparse(server).hostname}:{app['port']}"
