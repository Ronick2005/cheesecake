"""Turning a project folder into one file, and reading .env files."""

import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath
from typing import IO, Optional

LEAVE_OUT = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", ".DS_Store", ".next",
    ".ch.json", ".lab.json",
}  # fmt: skip


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def pack(folder: Path, file: IO[bytes]) -> list:
    """Write the folder as a tar.gz. Returns the .env files, which stay out: they hold secrets."""
    secret_files = []

    def keep(info: tarfile.TarInfo) -> Optional[tarfile.TarInfo]:
        name = PurePosixPath(info.name).name
        if name in LEAVE_OUT:
            return None
        if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
            secret_files.append(info.name)
            return None
        if os.name == "nt" and info.isfile():  # Windows has no "executable" flag to copy
            with (folder / info.name).open("rb") as f:
                info.mode = 0o755 if f.read(2) == b"#!" else 0o644
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        return info

    with tarfile.open(fileobj=file, mode="w:gz") as tar:
        tar.add(folder, arcname=".", filter=keep)
    return secret_files


def last_commit(folder: Path) -> str:
    """The latest Git message describes a deployment well when no --message is given."""
    command = ["git", "-C", str(folder), "log", "-1", "--pretty=%s"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def read_env(path: str) -> dict:
    env = {}
    for raw in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = re.sub(r"^export\s+", "", raw.strip())
        if not line or line.startswith("#"):
            continue
        key, equals, value = line.partition("=")
        if not equals or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key.strip()):
            sys.exit(f"This line in {path} is not NAME=value: {line[:60]}")
        value = value.strip()
        quoted = re.fullmatch(r"""(["'])(.*)\1(\s+#.*)?""", value)
        env[key.strip()] = quoted[2] if quoted else re.sub(r"\s+#.*$", "", value)
    return env
