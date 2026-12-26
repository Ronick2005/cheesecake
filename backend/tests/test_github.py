"""Connected repositories, against real Git repositories on this disk instead of GitHub."""

import subprocess
import time
from pathlib import Path

import pytest
from conftest import Client, Docker, SignUp

from cheesecake.database import database, value
from cheesecake.services import github
from cheesecake.services.deployments import queue_from_github


def git(repo: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
    command = ["git", "-C", str(repo), *identity, *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, message: str, files: dict[str, str]) -> str:
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """acme/shop is public. acme/secret opens only with a key."""

    def address(name: str, key: str | None) -> str:
        if name.lower() == "acme/secret" and not key:
            return str(tmp_path / "nothing-here")
        return str(tmp_path / "github" / "shop")

    monkeypatch.setattr(github, "ALLOWED_PROTOCOLS", "file")
    monkeypatch.setattr(github, "_address", address)
    monkeypatch.setattr(github, "_failures", type(github._failures)(int))
    folder = tmp_path / "github" / "shop"
    folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    commit(folder, "First", {"index.html": "hi", "api/index.html": "api"})
    git(folder, "branch", "dev")
    return folder


def wait(client: Client, app: str, nth: int = 1) -> dict:
    """The app's nth version, once it is done. Numbers are shared by all apps, so do not guess."""
    for _ in range(400):
        versions = client.get(f"/apps/{app}/history").json()[::-1]
        if len(versions) >= nth and versions[nth - 1]["status"] != "building":
            return versions[nth - 1]
        time.sleep(0.05)
    raise AssertionError("the deployment did not finish")


def connect(client: Client, *branches: str, **more: object) -> None:
    wanted = [{"branch": b, "name": f"shop-{b}"} for b in branches]
    answer = client.post("/repos/deploy", {"repo": "acme/shop", "branches": wanted, **more})
    assert answer.status_code == 200, answer.text


@pytest.mark.parametrize(
    "text",
    [
        "acme/shop",
        " https://github.com/acme/shop ",
        "github.com/acme/shop.git",
        "git@github.com:acme/shop.git",
        "https://github.com/acme/shop/tree/main",
    ],
)
def test_ways_to_write_a_repository(text: str) -> None:
    assert github.parse_repo(text) == "acme/shop"


@pytest.mark.parametrize("text", ["", "shop", "-x/y", "https://gitlab.com/a/b", "a/..", "a b/c"])
def test_not_a_repository(owner: Client, text: str) -> None:
    assert owner.post("/repos/check", {"repo": text}).status_code == 400


def test_one_app_per_branch(owner: Client, repo: Path) -> None:
    found = owner.post("/repos/check", {"repo": "acme/shop"}).json()
    assert (found["default"], found["branches"], found["private"]) == (
        "main",
        ["main", "dev"],
        False,
    )
    connect(owner, "main", "dev", env={"A": "1"})
    assert wait(owner, "shop-main")["status"] in ("live", "ok")
    assert wait(owner, "shop-dev")["note"] == "First"
    assert owner.get("/apps/shop-dev/env").json() == {"A": "1"}


def test_only_new_commits_deploy(owner: Client, repo: Path) -> None:
    connect(owner, "main", "dev")
    wait(owner, "shop-main")
    wait(owner, "shop-dev")
    started: list[str] = []
    github.check_branches(lambda app, user: started.append(app))
    assert started == []
    sha = commit(repo, "Second", {"index.html": "two"})
    github.check_branches(lambda app, user: started.append(app))
    github.check_branches(lambda app, user: started.append(app))
    assert started == ["shop-main"], "once, even if that commit fails"
    queue_from_github("shop-main", "olga")
    version = wait(owner, "shop-main", 2)
    assert (version["commit_sha"], version["source"], version["note"]) == (sha, "push", "Second")


def test_automatic_deployments_can_be_off(owner: Client, repo: Path) -> None:
    connect(owner, "main")
    wait(owner, "shop-main")
    assert owner.post("/apps/shop-main/source", {"auto": False}).status_code == 200
    commit(repo, "Second", {"index.html": "two"})
    started: list[str] = []
    github.check_branches(lambda app, user: started.append(app))
    assert started == []


def test_a_folder_of_the_repository(owner: Client, repo: Path) -> None:
    connect(owner, "main", root="/api/")
    assert wait(owner, "shop-main")["status"] == "live"
    assert owner.get("/apps/shop-main").json()["source"]["root"] == "api"
    change = {"root": "nowhere"}
    assert owner.post("/apps/shop-main/source", change).status_code == 200
    assert wait(owner, "shop-main", 2)["status"] == "failed"
    assert owner.post("/apps/shop-main/source", {"root": "../x"}).status_code == 400


def test_links_out_of_the_project_are_left_out(owner: Client, repo: Path) -> None:
    (repo / "passwords").symlink_to("/etc/passwd")
    (repo / "fine").symlink_to("index.html")
    commit(repo, "Links", {})
    connect(owner, "main")
    wait(owner, "shop-main")
    log = owner.get("/apps/shop-main/deployments/1").json()["log"]
    assert "Left out passwords" in log and "Left out fine" not in log


def test_private_repositories(owner: Client, sign_up: SignUp, repo: Path) -> None:
    """Both get their own key, and the private half never leaves the server."""
    first = owner.post("/repos/check", {"repo": "acme/Secret"}).json()
    assert first["private"] is True
    with database() as db:
        keys = db.execute("SELECT * FROM repo_keys").fetchall()
    assert [(k["tenant"], k["repo"]) for k in keys] == [("olga", "acme/secret")]
    assert "PRIVATE" in keys[0]["private"] and keys[0]["public"].startswith("ssh-ed25519")
    sign_up("stan")
    assert github.ensure_key("stan", "acme/secret")["public"] != keys[0]["public"]


def test_a_repository_that_does_not_open(
    owner: Client, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(github, "_address", lambda name, key: "/nothing/here")
    answer = owner.post("/repos/check", {"repo": "acme/shop"}).json()
    assert answer["needs_key"] is True and "PRIVATE" not in str(answer)
    wanted = {"repo": "acme/shop", "branches": [{"branch": "main", "name": "shop"}]}
    assert owner.post("/repos/deploy", wanted).status_code == 400


def test_nothing_is_created_if_one_branch_is_wrong(owner: Client, repo: Path) -> None:
    wanted = [{"branch": "main", "name": "shop"}, {"branch": "--x", "name": "other"}]
    answer = owner.post("/repos/deploy", {"repo": "acme/shop", "branches": wanted})
    assert answer.status_code == 400
    assert owner.get("/apps").json() == []


def test_a_deleted_branch_is_reported(owner: Client, repo: Path) -> None:
    connect(owner, "dev")
    wait(owner, "shop-dev")
    git(repo, "branch", "-D", "dev")
    github.check_branches(lambda app, user: None)
    assert "no longer on GitHub" in owner.get("/apps/shop-dev").json()["source"]["error"]


def test_disconnecting_forgets_the_key_with_the_last_app(owner: Client, repo: Path) -> None:
    for name in ("one", "two"):
        wanted = [{"branch": "main", "name": f"app-{name}"}]
        owner.post("/repos/deploy", {"repo": "acme/secret", "branches": wanted})
    wait(owner, "app-one")
    wait(owner, "app-two")
    for name, keys in (("one", 1), ("two", 0)):
        assert owner.delete(f"/apps/app-{name}/source").status_code == 200
        with database() as db:
            assert value(db, "SELECT count(*) FROM repo_keys") == keys


def test_a_dockerfile_from_the_dashboard(owner: Client, repo: Path, docker: Docker) -> None:
    connect(owner, "main", dockerfile="FROM nginx\r\nEXPOSE 81")
    wait(owner, "shop-main")
    text = "FROM nginx\nEXPOSE 81\n"
    assert owner.get("/apps/shop-main/dockerfile").json() == {"custom": text, "used": text}
    assert docker.containers["lab-shop-main"]["env"] == "PORT=81\n"
    assert owner.post("/apps/shop-main/dockerfile", {"text": "hello"}).status_code == 400
