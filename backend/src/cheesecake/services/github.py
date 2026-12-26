"""Connected GitHub repositories: branches, keys and fetching code."""

import contextlib
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

from ..config import settings
from ..database import Connection, Row, database, value
from ..errors import ApiError
from ..runtime import apps, state_lock
from .containers import Emit

log = logging.getLogger(__name__)

# From GitHub's documentation, "GitHub's SSH key fingerprints".
HOST_KEY = (
    "github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl"
)
ALLOWED_PROTOCOLS = "https:ssh"
CLONE_SECONDS = 600
FAILURES_BEFORE_WARNING = 4  # a short hiccup is not worth showing
_slots = threading.Semaphore(4)
_failures: defaultdict[tuple[str, str], int] = defaultdict(int)


class GitError(Exception):
    """GitHub refused, or could not be reached."""


class Access(NamedTuple):
    private: bool
    default: str | None
    branches: dict[str, str]  # branch -> newest commit


def parse_repo(text: str) -> str:
    """Accept owner/name, a GitHub web address or a clone address."""
    match = re.fullmatch(
        r"(?:(?:https?://)?(?:www\.)?github\.com/|git@github\.com:)?"
        r"([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9._-]+?)(?:\.git)?(?:/.*)?",
        text.strip(),
    )
    if not match or match[2] in (".", ".."):
        raise ApiError("Give a GitHub repository as owner/name or its web address.")
    return f"{match[1]}/{match[2]}"


@contextlib.contextmanager
def _git_env(key: str | None) -> Iterator[dict[str, str]]:
    """Git that never asks questions, ignores local settings, and only talks https or ssh."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_ALLOW_PROTOCOL": ALLOWED_PROTOCOLS,
        "GIT_LFS_SKIP_SMUDGE": "1",
        "LC_ALL": "C.UTF-8",
    }
    if not key:
        yield env
        return
    with tempfile.TemporaryDirectory(dir=settings.data) as folder:
        for name, text in (("key", key), ("hosts", HOST_KEY + "\n")):
            path = Path(folder, name)
            path.write_text(text)
            path.chmod(0o600)
        env["GIT_SSH_COMMAND"] = (
            f"ssh -F /dev/null -i {folder}/key -o IdentitiesOnly=yes -o BatchMode=yes "
            f"-o UserKnownHostsFile={folder}/hosts -o StrictHostKeyChecking=yes "
            "-o ConnectTimeout=10"
        )
        yield env


def _address(repo: str, key: str | None) -> str:
    return f"git@github.com:{repo}.git" if key else f"https://github.com/{repo}.git"


def _last_line(text: str, otherwise: str) -> str:
    return (text.strip().splitlines() or [otherwise])[-1]


def list_branches(repo: str, key: str | None = None) -> tuple[str | None, dict[str, str]]:
    """Returns the default branch, and every branch with its newest commit."""
    command = ["git", "ls-remote", "--symref", "--", _address(repo, key), "HEAD", "refs/heads/*"]
    with _slots, _git_env(key) as env:
        try:
            result = subprocess.run(
                command, env=env, capture_output=True, text=True, errors="replace",
                timeout=25, check=False,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            raise GitError("GitHub did not answer in time.") from None
        except OSError:
            message = "Git is not installed on the server. Run the installer again."
            raise ApiError(message, 500) from None
    if result.returncode:
        raise GitError(_last_line(result.stderr, "GitHub refused the request."))
    default, branches = None, {}
    for line in result.stdout.splitlines():
        commit, _, ref = line.partition("\t")
        if commit.startswith("ref: refs/heads/"):
            default = commit.removeprefix("ref: refs/heads/")
        elif ref.startswith("refs/heads/"):
            branches[ref.removeprefix("refs/heads/")] = commit
    return default, branches


# ---- deploy keys


def find_key(tenant: str, repo: str) -> Row | None:
    with database() as db:
        row: Row | None = db.execute(
            "SELECT * FROM repo_keys WHERE tenant=? AND repo=?", (tenant, repo.lower())
        ).fetchone()
    return row


def ensure_key(tenant: str, repo: str) -> Row:
    """The read-only key for one private repository. GitHub gets the public half."""
    with state_lock:
        if key := find_key(tenant, repo):
            return key
        with tempfile.TemporaryDirectory(dir=settings.data) as folder:
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"cheesecake-{tenant}",
                 "-f", f"{folder}/k"],
                check=True, capture_output=True,
            )  # fmt: skip
            private = Path(folder, "k").read_text()
            public = Path(folder, "k.pub").read_text().strip()
        with database() as db:
            db.execute(
                "INSERT INTO repo_keys VALUES(?,?,?,?)", (tenant, repo.lower(), private, public)
            )
        return {"tenant": tenant, "repo": repo.lower(), "private": private, "public": public}


def open_repo(tenant: str, repo: str) -> Access:
    """Try without a key, then with the tenant's key. Raises GitError if neither works."""
    with contextlib.suppress(GitError):
        return Access(False, *list_branches(repo))
    return Access(True, *list_branches(repo, ensure_key(tenant, repo)["private"]))


# ---- links between apps and branches


def save_link(db: Connection, app: str, link: Row, user: str) -> None:
    db.execute(
        "INSERT OR REPLACE INTO links(app,repo,branch,root,port,private,auto,user,seen) "
        "VALUES(:app,:repo,:branch,:root,:port,:private,:auto,:user,:seen)",
        {**link, "app": app, "user": user},
    )


def drop_link(db: Connection, app: Row) -> None:
    """Disconnect an app, and forget the repository's key once no app in the tenant uses it."""
    repo = value(db, "SELECT repo FROM links WHERE app=?", app["name"])
    if not repo:
        return
    db.execute("DELETE FROM links WHERE app=?", (app["name"],))
    db.execute(
        "DELETE FROM repo_keys WHERE tenant=? AND repo=? AND NOT EXISTS("
        "SELECT 1 FROM links l JOIN apps a ON a.name=l.app "
        "WHERE a.tenant=repo_keys.tenant AND lower(l.repo)=repo_keys.repo)",
        (app["tenant"], repo.lower()),
    )


# ---- fetching code


def _folder_size(path: Path) -> int:
    total = 0
    for folder, _, files in os.walk(path):
        for name in files:
            with contextlib.suppress(OSError):
                total += Path(folder, name).lstat().st_size
    return total


def _clone(link: Row, key: str | None, target: Path, env: dict[str, str]) -> str | None:
    """One attempt. Returns git's complaint, or None."""
    shutil.rmtree(target, ignore_errors=True)
    process = subprocess.Popen(
        ["git", "clone", "-q", "--depth", "1", "--single-branch", "--no-tags",
         "--branch", link["branch"], "--", _address(link["repo"], key), str(target)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace",
    )  # fmt: skip
    started = time.time()
    while True:
        try:
            complaint = process.communicate(timeout=2)[1]
            return _last_line(complaint, "unknown error") if process.returncode else None
        except subprocess.TimeoutExpired:
            too_slow = time.time() - started > CLONE_SECONDS
            if too_slow or _folder_size(target) > 4 * settings.max_upload:
                process.kill()
                process.communicate()
                raise ApiError("The repository is too large to fetch.") from None


def remove_outside_links(source: Path, emit: Emit) -> None:
    """A link that leaves the project could pull the server's own files into a build."""
    base = source.resolve()
    for folder, folders, files in os.walk(source):
        for name in folders + files:
            path = Path(folder, name)
            if path.is_symlink() and not path.resolve().is_relative_to(base):
                shown = path.relative_to(source)
                emit(f"Left out {shown}: it links to a place outside the project.")
                path.unlink()


def fetch(app: Row, link: Row, version: int, target: Path, emit: Emit) -> Path:
    """Get the newest commit of the connected branch. Returns the project folder."""
    key = ensure_key(app["tenant"], link["repo"])["private"] if link["private"] else None
    emit(f"Getting {link['repo']}, branch {link['branch']}")
    with _git_env(key) as env:
        for attempt in range(3):
            if attempt:
                time.sleep(4)
            problem = _clone(link, key, target, env)
            if not problem:
                break
        else:
            raise ApiError(f"Could not get the code from GitHub: {problem}")
        lines = subprocess.run(
            ["git", "-C", str(target), "log", "-1", "--pretty=%H%n%s"],
            env=env, capture_output=True, text=True, errors="replace", check=True,
        ).stdout.splitlines()  # fmt: skip
    commit, note = lines[0], lines[1] if len(lines) > 1 else ""
    emit(f"Commit {commit[:7]}: {note}")
    with database() as db:
        db.execute(
            "UPDATE deployments SET commit_sha=?, note=? WHERE id=?", (commit, note[:200], version)
        )
        db.execute("UPDATE links SET seen=?, error='' WHERE app=?", (commit, app["name"]))
    shutil.rmtree(target / ".git", ignore_errors=True)
    remove_outside_links(target, emit)
    if not link["root"]:
        return target
    project = (target / link["root"]).resolve()
    if not project.is_relative_to(target.resolve()) or not project.is_dir():
        raise ApiError(f"There is no folder called '{link['root']}' in this branch.")
    return project


# ---- watching branches


def check_branches(deploy: Callable[[str, str], None]) -> None:
    """Call deploy(app, user) for every connected app whose branch has a new commit."""
    groups: defaultdict[tuple[str, str], list[Row]] = defaultdict(list)
    with database() as db:
        rows = db.execute(
            "SELECT l.*, a.tenant FROM links l JOIN apps a ON a.name=l.app "
            "JOIN tenants t ON t.slug=a.tenant WHERE l.auto=1 AND t.status='active'"
        ).fetchall()
    for row in rows:
        groups[row["tenant"] if row["private"] else "", row["repo"]].append(row)
    if groups:
        with ThreadPoolExecutor(4) as pool:
            checks = [
                pool.submit(_check_repo, group, links, deploy) for group, links in groups.items()
            ]
        for check in checks:
            check.result()  # raises here if a check went wrong


def _check_repo(
    group: tuple[str, str], links: list[Row], deploy: Callable[[str, str], None]
) -> None:
    tenant, repo = group
    try:
        key = find_key(tenant, repo) if tenant else None
        branches = list_branches(repo, key["private"] if key else None)[1]
    except (GitError, ApiError) as e:
        _failures[group] += 1
        if _failures[group] == FAILURES_BEFORE_WARNING:
            _set_errors(links, f"Cannot reach {repo} on GitHub: {e}"[:300])
        return
    _failures.pop(group, None)
    for link in links:
        app, newest = link["app"], branches.get(link["branch"])
        error = "" if newest else f"The branch {link['branch']} is no longer on GitHub."
        if error != link["error"]:
            _set_errors([link], error)
        waiting = apps.is_queued(app) or apps.is_busy(app)
        if newest and newest != link["seen"] and not waiting:
            with database() as db:  # remembered now, so a commit that fails is not tried again
                db.execute("UPDATE links SET seen=? WHERE app=?", (newest, app))
            deploy(app, link["user"])


def _set_errors(links: list[Row], error: str) -> None:
    with database() as db:
        for link in links:
            db.execute("UPDATE links SET error=? WHERE app=?", (error, link["app"]))
