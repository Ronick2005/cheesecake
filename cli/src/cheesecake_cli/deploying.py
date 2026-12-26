"""Deploying a folder or a GitHub repository."""

import json
import os
import sys
import tempfile
import time
from argparse import Namespace
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote, urlencode

from . import settings
from .api import call, upload
from .output import address
from .packing import last_commit, pack, read_env, slug

MEGABYTE = 1024 * 1024
MAX_NAME = 40


def up(args: Namespace) -> None:
    folder = Path(args.path).resolve()
    if not folder.is_dir():
        sys.exit(f"{folder} is not a folder.")
    known = settings.app_of(folder)
    name = args.name or known or slug(folder.name)
    limit = call("GET", "/api/me")["max_upload"]
    query = {
        "ping": 1,
        "source": "github" if os.environ.get("GITHUB_ACTIONS") else "terminal",
        "note": (args.message or last_commit(folder))[:200],
    }
    if args.port:
        query["port"] = args.port
    if args.preview:
        query["preview"] = 1
    with tempfile.TemporaryFile() as file:
        secret_files = pack(folder, file)
        size = file.tell()
        file.seek(0)
        if size > limit:
            sys.exit(
                f"The folder is {size // MEGABYTE} MB packed; the limit is {limit // MEGABYTE} MB."
            )
        if secret_files:
            print(
                "Not uploaded:", ", ".join(secret_files), "(set these with: ch env set KEY=value)"
            )
        print(f"Deploying {name} ({size / MEGABYTE:.1f} MB)...", flush=True)
        path = f"/api/apps/{name}/deploy?{urlencode(query, quote_via=quote)}"
        result = _show_progress(upload(path, file, size))
    if not result:
        hint = f"The deployment may still finish; check: ch history -a {name}"
        sys.exit(f"Lost the connection. {hint}")
    if not known:
        settings.remember_app(folder, name)
    version = result["deployment"]
    if result.get("preview"):
        print(f"\nPreview for one hour: {address(result)}  (version {version})")
        print(f"Make it live with: ch rollback --to {version} -a {name}")
    else:
        print(f"\nLive: {address(result)}  (version {version})")


def _show_progress(lines: Any) -> Optional[Any]:
    """Prints the build output. Returns the result, or None if the connection broke."""
    result = None
    for line in lines:
        message = json.loads(line)
        if "log" in message:
            print("  " + message["log"], flush=True)
        elif "error" in message:
            sys.exit("Deployment failed: " + message["error"])
        elif "result" in message:
            result = message["result"]
    return result


def _follow(name: str, after: int) -> None:
    """Print a deployment that runs on the server until it is done."""
    shown, version = 0, None
    while True:
        if version is None:
            newer = [d["id"] for d in call("GET", f"/api/apps/{name}/history") if d["id"] > after]
            version = min(newer, default=None)
        if version is not None:
            deployment = call("GET", f"/api/apps/{name}/deployments/{version}")
            lines = deployment["log"].split("\n") if deployment["log"] else []
            for line in lines[shown:]:
                print("  " + line, flush=True)
            shown = max(shown, len(lines))
            if deployment["status"] == "failed":
                sys.exit(f"Version {version} of {name} failed.")
            if deployment["status"] != "building":
                print(f"\nLive: {address(call('GET', f'/api/apps/{name}'))}  (version {version})")
                return
        time.sleep(1.5)


def _open_repo(repo: str) -> Any:
    """Ask for the key to be added on GitHub until the server can read the repository."""
    while True:
        found = call("POST", "/api/repos/check", {"repo": repo})
        if not found.get("needs_key"):
            return found
        print(
            f"Cannot open {found['repo']} yet. Check the spelling. If it is private, add this key"
        )
        print(f"once at {found['add_url']}\n(leave write access off):\n\n  {found['public_key']}\n")
        if not sys.stdin.isatty():
            sys.exit(1)
        input("Press Enter when it is added... ")


def connect(args: Namespace) -> None:
    """Create an app per branch of a GitHub repository. Pushes then deploy by themselves."""
    found = _open_repo(args.repo)
    repo, default = found["repo"], found["default"]
    branches = args.branch or [default or found["branches"][0]]
    base = args.name or slug(repo.split("/")[1])
    main_branch = default if default in branches else branches[0]
    wanted = [
        {
            "branch": branch,
            "name": base
            if branch == main_branch
            else f"{base}-{slug(branch)}"[:MAX_NAME].rstrip("-"),
        }
        for branch in branches
    ]
    dockerfile = Path(args.dockerfile).read_text(encoding="utf-8") if args.dockerfile else ""
    request = {
        "repo": repo,
        "branches": wanted,
        "root": args.folder or "",
        "port": args.port,
        "env": read_env(args.env_file) if args.env_file else {},
        "dockerfile": dockerfile,
    }
    created = call("POST", "/api/repos/deploy", request)["apps"]
    for app in wanted:
        print(f"{app['name']} deploys on every push to {repo}, {app['branch']}")
    for name in created:
        print(f"\nDeploying {name}...")
        _follow(name, 0)


def disconnect(args: Namespace) -> None:
    name = settings.chosen_app(args.app)
    call("DELETE", f"/api/apps/{name}/source")
    print(f"{name} keeps running. New pushes no longer deploy.")


def deploy(args: Namespace) -> None:
    name = settings.chosen_app(args.app)
    versions = [d["id"] for d in call("GET", f"/api/apps/{name}/history")]
    call("POST", f"/api/apps/{name}/source/deploy")
    _follow(name, max(versions, default=0))
