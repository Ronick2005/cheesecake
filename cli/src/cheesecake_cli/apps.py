"""Looking after apps that are deployed."""

import sys
import time
from argparse import Namespace

from .api import call, stream
from .output import address, table
from .packing import read_env
from .settings import chosen_app


def list_apps(_: Namespace) -> None:
    apps = call("GET", "/api/apps")
    if not apps:
        print("No apps yet. Go to a project folder and run: ch up")
        return
    rows = [
        [app["name"], app["status"], app["deployment"] or "-", app["by"] or "-", address(app)]
        for app in apps
    ]
    table(["NAME", "STATUS", "VERSION", "DEPLOYED BY", "URL"], rows)


def logs(args: Namespace) -> None:
    follow = "&follow=1" if args.follow else ""
    path = f"/api/apps/{chosen_app(args.app)}/logs?ping=1&tail={args.lines}{follow}"
    try:
        with stream(path) as response:
            while chunk := response.read1(65536):
                sys.stdout.write(chunk.replace(b"\0", b"").decode(errors="replace"))
                sys.stdout.flush()
    except KeyboardInterrupt:
        pass


def run_action(args: Namespace) -> None:
    """start, stop and restart."""
    name = chosen_app(args.app)
    call("POST", f"/api/apps/{name}/{args.command}")
    print(f"{name}: {args.command} done.")


def public(args: Namespace) -> None:
    name = chosen_app(args.app)
    url = call("POST", f"/api/apps/{name}/public", {"public": args.op == "on"})["url"]
    print(f"{name} is public at {url}" if url else f"{name} is now only on your own network.")


def delete(args: Namespace) -> None:
    question = f"Delete {args.app} and its stored data for good? Type the app name to confirm: "
    if not args.yes and input(question) != args.app:
        sys.exit("Cancelled.")
    call("DELETE", f"/api/apps/{args.app}")
    print(f"Deleted {args.app}.")


def env(args: Namespace) -> None:
    name = chosen_app(args.app)
    if args.op == "list":
        for key, value in sorted(call("GET", f"/api/apps/{name}/env").items()):
            print(f"{key}  (value hidden for readers)" if value is None else f"{key}={value}")
        return
    if not args.vars:
        sys.exit("Give at least one variable.")
    if args.op == "import":
        change = {"set": read_env(args.vars[0])}
    elif args.op == "set":
        if any("=" not in pair for pair in args.vars):
            sys.exit("Use KEY=value.")
        change = {"set": dict(pair.split("=", 1) for pair in args.vars)}
    else:
        change = {"unset": args.vars}
    for note in call("POST", f"/api/apps/{name}/env", change)["notes"]:
        print(note)
    print(f"Saved settings for {name}.")


def history(args: Namespace) -> None:
    versions = call("GET", f"/api/apps/{chosen_app(args.app)}/history")
    rows = [
        [
            v["id"],
            v["status"],
            v["user"],
            time.strftime("%Y-%m-%d %H:%M", time.localtime(v["created"])),
            v["note"],
        ]
        for v in versions
    ]
    table(["VERSION", "STATUS", "BY", "WHEN", "CHANGE"], rows)


def rollback(args: Namespace) -> None:
    name = chosen_app(args.app)
    result = call("POST", f"/api/apps/{name}/rollback", {"id": args.to})
    for note in result["notes"]:
        print(note)
    print(f"{name} is now on version {result['deployment']}.")
