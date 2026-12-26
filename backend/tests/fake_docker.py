"""Stands in for the docker command in tests. Containers are lines in a JSON file.

An image whose files contain the word CRASH starts and stops again right away. A Dockerfile that
contains FAIL does not build.
"""

import fcntl
import json
import os
import sys
from pathlib import Path

STATE = Path(os.environ["FAKE_DOCKER_STATE"])


def load() -> dict:
    empty = {"containers": {}, "images": {}, "calls": []}
    return json.loads(STATE.read_text()) if STATE.exists() else empty


def option(args: list, name: str) -> str:
    return args[args.index(name) + 1] if name in args else ""


def run(args: list, state: dict) -> tuple[int, str]:
    containers, images = state["containers"], state["images"]
    match args:
        case ["build", *rest]:
            files = [p for p in Path(rest[-1]).rglob("*") if p.is_file()]
            text = "".join(p.read_text(errors="replace") for p in files)
            if "FAIL" in Path(option(rest, "-f")).read_text():
                return 1, "#5 [2/3] RUN false\nerror: it broke"
            images[option(rest, "-t")] = "CRASH" in text
            return 0, "#4 [1/2] FROM base\n#5 [2/2] COPY . ."
        case ["run", *rest]:
            image = next((i for i in images if i in rest), "")
            if not image and "nginx:alpine" not in rest:
                return 125, "no such image"
            env = Path(option(rest, "--env-file")).read_text() if "--env-file" in rest else ""
            state_ = "exited" if images.get(image) else "running"
            containers[option(rest, "--name")] = {"state": state_, "image": image, "env": env}
            return 0, "id"
        case ["container", "inspect", "-f", _, name]:
            found = containers.get(name)
            return (0, f"{found['state']} 0") if found else (1, "no such container")
        case ["ps", *_]:
            return 0, "\n".join(f"{n} {c['state']}" for n, c in containers.items())
        case ["rename", old, new]:
            containers[new] = containers.pop(old)
        case ["rm", "-f", name]:
            containers.pop(name, None)
        case ["rmi", name]:
            images.pop(name, None)
        case ["stop", *_, name] | ["start" | "restart", name]:
            if name not in containers:
                return 1, f"No such container: {name}"
            containers[name]["state"] = "exited" if args[0] == "stop" else "running"
        case ["volume", "inspect", *_]:
            return 0, str(STATE.parent / "missing")
        case ["logs", *_]:
            return 0, "hello from the app"
        case ["stats", *_]:
            return 0, "0.50%|12MiB / 512MiB"
    return 0, ""


def main() -> int:
    lock = STATE.with_suffix(".lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX)  # several deployments may run at once
    state = load()
    code, output = run(sys.argv[1:], state)
    state["calls"].append(sys.argv[1:])
    STATE.write_text(json.dumps(state))
    print(output)
    return code


if __name__ == "__main__":
    sys.exit(main())
