"""What ch remembers: the login in ~/.ch, and which app a folder belongs to."""

import contextlib
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from .default_server import DEFAULT_SERVER

CONFIG = Path.home() / ".ch" / "config.json"
MARKER = ".ch.json"
OLD_MARKER = ".lab.json"  # from when the command was called lab


@dataclass
class Settings:
    server: str = DEFAULT_SERVER
    token: Optional[str] = None
    tenant: Optional[str] = None

    def save(self) -> None:
        CONFIG.parent.mkdir(mode=0o700, exist_ok=True)
        handle = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(handle, "w") as f:
            json.dump(asdict(self), f)


def load() -> Settings:
    """Environment variables win over the saved login."""
    try:
        saved = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        saved = {}
    return Settings(
        server=os.environ.get("CH_SERVER") or saved.get("server") or DEFAULT_SERVER,
        token=os.environ.get("CH_TOKEN") or saved.get("token"),
        tenant=os.environ.get("CH_TENANT") or saved.get("tenant"),
    )


def forget() -> None:
    CONFIG.unlink(missing_ok=True)


def app_of(folder: Path) -> Optional[str]:
    for marker in (MARKER, OLD_MARKER):
        try:
            return str(json.loads((folder / marker).read_text())["app"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def remember_app(folder: Path, name: str) -> None:
    with contextlib.suppress(OSError):  # a read-only folder just needs --name next time
        (folder / MARKER).write_text(json.dumps({"app": name}) + "\n")


def chosen_app(name: Optional[str]) -> str:
    name = name or app_of(Path.cwd())
    if not name:
        sys.exit("Which app? Give its name, or run this in a folder you have deployed.")
    return name
