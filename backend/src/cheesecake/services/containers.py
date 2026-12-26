"""Starting app containers and replacing one version with another."""

import contextlib
import os
import shutil
import socket
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from ..config import settings
from ..database import Connection
from ..errors import ApiError
from .docker import APP_LABEL, container, container_state, docker, image, volume

Emit = Callable[[str], None]

START_SECONDS = 30  # how long to watch a new container for a crash or a first response
CHECK_SECONDS = 1  # pause between looks
SETTLE_SECONDS = 4  # a container that answers must also stay up this long
INIT_DIRS = ["/usr/libexec/docker", "/usr/lib/docker", "/usr/local/libexec/docker"]


def port_is_free(port: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))  # noqa: S104 - docker publishes on every address too
        except OSError:
            return False
        return True


def free_port(db: Connection) -> int:
    rows = db.execute("SELECT host_port FROM apps UNION SELECT host_port FROM previews")
    used = {row["host_port"] for row in rows}
    for port in range(settings.app_port_min, settings.app_port_max + 1):
        if port not in used and port_is_free(port):
            return port
    raise ApiError("No free app ports left on the server.", 507)


def answers_http(port: int) -> bool:
    """Any HTTP response counts, even an error page."""
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).close()
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False
    return True


def silent_warning(inner_port: int) -> str:
    return (
        f"Warning: running, but no web response on container port {inner_port} yet. "
        "If the app listens on another port, change the port."
    )


def _init_option() -> list[str]:
    # Without an init process, Python and Node ignore the stop signal and take 10 seconds to stop.
    path = os.pathsep.join([os.environ.get("PATH", ""), *INIT_DIRS])
    return ["--init"] if shutil.which("docker-init", path=path) else []


def run_container(
    name: str,
    app: str,
    version: int,
    inner_port: int,
    env: dict[str, str],
    host_port: int,
    *options: str,
) -> tuple[str | None, bool]:
    """Start a container and watch it for a moment. Returns (problem or None, did it answer)."""
    handle, env_file = tempfile.mkstemp(dir=settings.data)
    try:
        with os.fdopen(handle, "w") as f:
            f.writelines(f"{k}={v}\n" for k, v in {"PORT": str(inner_port), **env}.items())
        result = docker(
            "run", "-d", *_init_option(), "--name", name,
            "--label", f"{APP_LABEL}={app}",
            "--memory", settings.app_memory, "--cpus", settings.app_cpus,
            "--pids-limit", "512", "--security-opt", "no-new-privileges",
            "--log-opt", "max-size=10m", "--log-opt", "max-file=3",
            "--env-file", env_file, *options,
            "-p", f"{host_port}:{inner_port}", image(app, version),
        )  # fmt: skip
    finally:
        Path(env_file).unlink()
    if result.returncode:
        return result.stdout.strip(), False

    started, answered = time.time(), False
    while time.time() - started < START_SECONDS:
        time.sleep(CHECK_SECONDS)
        status, restarts = container_state(name)
        if status != "running" or restarts:
            output = docker("logs", "--tail", "40", name).stdout
            return f"the app crashed on startup:\n{output}", False
        answered = answered or answers_http(host_port)
        if answered and time.time() - started >= SETTLE_SECONDS:
            break
    return None, answered


def _prepare_volume(app: str) -> str:
    """The app's /data. Apps that do not run as root must be able to write to it too."""
    name = volume(app)
    docker("volume", "create", name)
    mount = Path(docker("volume", "inspect", "-f", "{{.Mountpoint}}", name).stdout.strip())
    with contextlib.suppress(OSError):
        if not any(mount.iterdir()):
            mount.chmod(0o777)
    return name


def replace_container(
    app: str, version: int, inner_port: int, env: dict[str, str], host_port: int, emit: Emit
) -> None:
    """Put a version live. If it crashes, the one that was running comes back."""
    name, previous = container(app), f"{container(app)}-prev"
    docker("rm", "-f", previous)
    old_state = container_state(name)[0]
    if old_state is not None:
        docker("stop", "-t", "10", name)
        docker("rename", name, previous)
    problem, answered = run_container(
        name, app, version, inner_port, env, host_port,
        "--restart", "unless-stopped", "-v", f"{_prepare_volume(app)}:/data",
    )  # fmt: skip
    if problem:
        docker("rm", "-f", name)
        if old_state is not None:
            docker("rename", previous, name)
            if old_state == "running":
                docker("start", name)
            problem += "\nThe previous version has been put back."
        raise ApiError(problem)
    docker("rm", "-f", previous)
    if not answered:
        emit(silent_warning(inner_port))
