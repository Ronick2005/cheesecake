"""From a folder of files to a Docker image."""

import hashlib
import json
import os
import re
import tarfile
import zipfile
import zlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from ..config import settings
from ..errors import ApiError, TooLarge

# Settings with these prefixes end up in the browser by design, so builds may see them.
PUBLIC_PREFIXES = ("NEXT_PUBLIC_", "VITE_", "REACT_APP_", "PUBLIC_", "NUXT_PUBLIC_", "GATSBY_")
LEAVE_OUT = {".git", "node_modules", "__MACOSX", ".DS_Store", ".venv", "__pycache__"}
MAX_FINGERPRINTS = 5000

_STATIC = """\
FROM nginx:alpine
COPY . /usr/share/nginx/html
RUN cd /usr/share/nginx/html && rm -rf .env* .git*
"""
_NODE = """\
FROM node:24-slim{stage}
WORKDIR /app
COPY package*.json ./
RUN {install}
{settings}COPY . .
"""
_NODE_STATIC = """\
RUN npm run build
RUN mkdir /out && if [ -d dist ]; then cp -r dist/. /out; else cp -r build/. /out; fi
FROM nginx:alpine
COPY --from=build /out /usr/share/nginx/html
"""
_PYTHON = """\
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD {command}
"""


@dataclass(frozen=True)
class Plan:
    """How to build a project. dockerfile is None when the project's own is used."""

    dockerfile: str | None
    port: int
    kind: str


def plan_build(
    source: Path, port: int | None = None, custom: str = "", visible: Iterable[str] = ()
) -> Plan:
    """Decide how to build a project.

    custom: a Dockerfile typed into the dashboard. visible: names of settings the build may see.
    """
    own = source / "Dockerfile"
    if custom or own.is_file():
        return _plan_dockerfile(custom or own.read_text(errors="replace"), bool(custom), port)
    if (source / "package.json").is_file():
        return _plan_node(source, port, visible)
    if (source / "requirements.txt").is_file():
        return _plan_python(source, port)
    if (source / "index.html").is_file():
        return Plan(_STATIC, 80, "static site")
    raise ApiError(
        "Nothing to deploy here: expected a Dockerfile, package.json, requirements.txt "
        "or index.html."
    )


def _plan_dockerfile(text: str, custom: bool, port: int | None) -> Plan:
    exposed = re.findall(r"^\s*EXPOSE\s+(\d+)", text, re.M | re.I)
    if not port and not exposed:
        raise ApiError(
            "The Dockerfile has no EXPOSE line. Add one, or set the port (--port in the terminal)."
        )
    kind = "Dockerfile from the dashboard" if custom else "Dockerfile"
    return Plan(text if custom else None, port or int(exposed[-1]), kind)


def _plan_node(source: Path, port: int | None, visible: Iterable[str]) -> Plan:
    try:
        scripts = json.loads((source / "package.json").read_text()).get("scripts", {})
    except (ValueError, AttributeError):
        raise ApiError("package.json is not valid JSON.") from None
    install = "npm ci" if (source / "package-lock.json").is_file() else "npm install"
    declared = "".join(f"ARG {name}\nENV {name}=${name}\n" for name in visible)
    if "start" in scripts:
        build = "RUN npm run build\n" if "build" in scripts else ""
        base = _NODE.format(stage="", install=install, settings=declared)
        return Plan(f'{base}{build}CMD ["npm","start"]\n', port or 3000, "Node.js app")
    if "build" in scripts:
        base = _NODE.format(stage=" AS build", install=install, settings=declared)
        return Plan(base + _NODE_STATIC, 80, "static site built with npm")
    raise ApiError("package.json needs a 'start' or 'build' script.")


def _plan_python(source: Path, port: int | None) -> Plan:
    command = None
    if (source / "Procfile").is_file():
        text = (source / "Procfile").read_text(errors="replace")
        match = re.search(r"^web:\s*(.+)$", text, re.M)
        command = match.group(1).strip() if match else None
    for script in ("main.py", "app.py"):
        if not command and (source / script).is_file():
            command = f"python {script}"
    if not command:
        raise ApiError("Add main.py, app.py, or a Procfile with a 'web:' line.")
    text = _PYTHON.format(command=json.dumps(["sh", "-c", command]))
    return Plan(text, port or 8000, "Python app")


def unpack(archive: Path, target: Path) -> Path:
    """Unpack a tar from ch or the dashboard, or a zip. Returns the project folder."""
    with archive.open("rb") as f:
        is_zip = f.read(4) == b"PK\x03\x04"
    try:
        return _unpack_zip(archive, target) if is_zip else _unpack_tar(archive, target)
    except (tarfile.TarError, zipfile.BadZipFile, OSError, EOFError, RuntimeError) as e:
        raise ApiError(f"Could not unpack the upload: {e}") from e


def _unpack_tar(archive: Path, target: Path) -> Path:
    with tarfile.open(archive) as tar:
        tar.extractall(target, filter="data")  # refuses links and paths that leave the folder
    return target


def _unpack_zip(archive: Path, target: Path) -> Path:
    def wanted(name: str) -> bool:
        parts = name.split("/")
        return not LEAVE_OUT & set(parts) and not re.fullmatch(r"\.env(\..*)?", parts[-1])

    with zipfile.ZipFile(archive) as z:
        entries = [entry for entry in z.infolist() if wanted(entry.filename)]
        if sum(entry.file_size for entry in entries) > 4 * settings.max_upload:
            raise TooLarge("The zip is too large once unpacked.")
        z.extractall(target, entries)  # noqa: S202 - zipfile drops ".." and absolute paths
    inside = list(target.iterdir())
    return inside[0] if len(inside) == 1 and inside[0].is_dir() else target


def make_readable(source: Path) -> None:
    """Let any user inside the container read the project.

    The server runs with a private umask, which would otherwise leave folders closed to images
    that do not run as root.
    """
    for folder, _, files in os.walk(source):
        Path(folder).chmod(0o755)
        for name in files:
            path = Path(folder, name)
            if not path.is_symlink():
                path.chmod(0o755 if path.stat().st_mode & 0o100 else 0o644)


def fingerprint(source: Path) -> bytes:
    """A hash of every file, so two versions can be compared later."""
    files: dict[str, list[str | int]] = {}
    for folder, _, names in os.walk(source):
        for name in names:
            path = Path(folder, name)
            if len(files) < MAX_FINGERPRINTS and path.is_file() and not path.is_symlink():
                digest = hashlib.sha1(usedforsecurity=False)
                with path.open("rb") as f:
                    while chunk := f.read(1 << 20):
                        digest.update(chunk)
                relative = str(path.relative_to(source))
                files[relative] = [digest.hexdigest()[:12], path.stat().st_size]
    return zlib.compress(json.dumps(files).encode())


def read_fingerprint(blob: bytes) -> dict[str, list[str | int]]:
    files: dict[str, list[str | int]] = json.loads(zlib.decompress(blob))
    return files
