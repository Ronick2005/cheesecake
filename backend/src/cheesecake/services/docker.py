"""A thin layer over the docker command."""

import subprocess

from ..config import MEGABYTE

# Container, image and volume names keep this prefix from the first version, so that apps
# deployed back then keep working.
PREFIX = "lab"
APP_LABEL = f"{PREFIX}.app"


def docker(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        check=False,
    )


def container(app: str) -> str:
    return f"{PREFIX}-{app}"


def volume(app: str) -> str:
    return f"{PREFIX}-{app}-data"


def image(app: str, version: int) -> str:
    return f"{PREFIX}/{app}:{version}"


def container_state(name: str) -> tuple[str | None, int]:
    """Returns (status, restart count). The status is None if there is no such container."""
    result = docker("container", "inspect", "-f", "{{.State.Status}} {{.RestartCount}}", name)
    if result.returncode:
        return None, 0
    status, restarts = result.stdout.split()[:2]
    return status, int(restarts)


def container_states() -> dict[str, str]:
    """Every app container and its state, in one call."""
    result = docker(
        "ps", "-a", "--filter", f"label={APP_LABEL}", "--format", "{{.Names}} {{.State}}"
    )
    pairs = (line.split() for line in result.stdout.splitlines())
    return {pair[0]: pair[1] for pair in pairs if len(pair) >= 2}


def parse_size(text: str) -> int:
    """Docker writes sizes as 12.5MiB, and people write limits as 512m."""
    number = text.strip().rstrip("BbIi").strip()
    scale = {"k": 1024, "m": MEGABYTE, "g": 1024 * MEGABYTE, "t": MEGABYTE * MEGABYTE}
    unit = scale.get(number[-1:].lower(), 1)
    try:
        return int(float(number[:-1] if unit > 1 else number) * unit)
    except ValueError:
        return 0


def usage() -> dict[str, tuple[float, int]]:
    """Processor percentage and memory in bytes of every running container."""
    result = docker("stats", "--no-stream", "--format", "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}")
    out = {}
    for line in result.stdout.splitlines():
        parts = line.split("|")
        if len(parts) == 3:
            try:
                cpu = float(parts[1].rstrip("%"))
            except ValueError:
                continue
            out[parts[0]] = (cpu, parse_size(parts[2].split("/")[0]))
    return out
