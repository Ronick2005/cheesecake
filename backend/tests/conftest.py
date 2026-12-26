"""Every test gets its own server: an empty database and a pretend Docker."""

import io
import json
import sys
import tarfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from cheesecake import background, database, runtime, security
from cheesecake.config import settings
from cheesecake.main import create_app
from cheesecake.routers import accounts, admin, apps, github, uploads
from cheesecake.services import apps as app_service
from cheesecake.services import containers, deployments, health, logins, previews, proxy, tenants
from cheesecake.services import github as github_service

PASSWORD = "a-long-password"


def pack(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, text in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(text.encode())
            tar.addfile(info, io.BytesIO(text.encode()))
    return buffer.getvalue()


class Docker:
    """What the pretend Docker has done so far."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @property
    def state(self) -> dict[str, Any]:
        empty = {"containers": {}, "images": {}, "calls": []}
        return json.loads(self.path.read_text()) if self.path.exists() else empty

    @property
    def containers(self) -> dict[str, Any]:
        return self.state["containers"]


class Client:
    """One signed-in person."""

    def __init__(self, http: TestClient, token: str = "", tenant: str = "") -> None:
        self.http = http
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}
        if tenant:
            self.headers["X-Tenant"] = tenant

    def request(self, method: str, path: str, **options: Any) -> Any:
        headers = {**self.headers, **options.pop("headers", {})}
        return self.http.request(method, f"/api{path}", headers=headers, **options)

    def get(self, path: str, **options: Any) -> Any:
        return self.request("GET", path, **options)

    def post(self, path: str, body: Any = None, **options: Any) -> Any:
        return self.request("POST", path, json=body, **options)

    def delete(self, path: str) -> Any:
        return self.request("DELETE", path)

    def deploy(self, name: str, files: dict[str, str] | None = None, **query: Any) -> Any:
        """Returns the last line of a deployment, or the refusal."""
        content = pack(files or {"index.html": "<h1>hi</h1>"})
        response = self.request("POST", f"/apps/{name}/deploy", content=content, params=query)
        if response.status_code != 200:
            return {"status": response.status_code, **response.json()}
        return json.loads(response.text.splitlines()[-1])


@pytest.fixture
def docker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Docker:
    command = tmp_path / "bin" / "docker"
    command.parent.mkdir()
    script = Path(__file__).with_name("fake_docker.py")
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" -S "{script}" "$@"\n')
    command.chmod(0o755)
    state = tmp_path / "docker.json"
    monkeypatch.setenv("PATH", f"{command.parent}:/usr/local/bin:/usr/bin:/bin")
    monkeypatch.setenv("FAKE_DOCKER_STATE", str(state))
    monkeypatch.setattr(containers, "answers_http", lambda port: True)
    monkeypatch.setattr(containers, "CHECK_SECONDS", 0)
    monkeypatch.setattr(containers, "SETTLE_SECONDS", 0)
    monkeypatch.setattr(proxy, "SETTLE_SECONDS", 0)
    return Docker(state)


@pytest.fixture
def http(tmp_path: Path, docker: Docker, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(settings, "data", tmp_path / "data")
    monkeypatch.setattr(settings, "web", tmp_path / "web")
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text("<title>Cheesecake</title>")
    monkeypatch.setattr(background, "start", lambda: None)
    registry = runtime.AppRegistry()
    for module in (admin, apps, github, uploads, health, github_service, deployments):
        name = "registry" if hasattr(module, "registry") else "apps"
        monkeypatch.setattr(module, name, registry)
    monkeypatch.setattr(app_service, "registry", registry)
    monkeypatch.setattr(accounts, "login_limiter", security.LoginLimiter())
    monkeypatch.setattr(accounts, "signup_limiter", security.SignupLimiter())
    monkeypatch.setattr(accounts, "login_requests", logins.LoginRequests())
    with TestClient(create_app()) as client:
        yield client


@pytest.fixture
def anyone(http: TestClient) -> Client:
    return Client(http)


@pytest.fixture
def admin_client(http: TestClient) -> Client:
    with database.database() as db:
        tenants.create_user(db, "chef", PASSWORD, admin=True)
        tenants.create_tenant(db, "chef", "chef", "active")
    return Client(http, security.create_token("chef", 1), "chef")


SignUp = Callable[..., Client]


@pytest.fixture
def sign_up(http: TestClient) -> SignUp:
    """sign_up("olga") gives olga a tenant of her own. role= and tenant= add her to another one."""

    def make(name: str, tenant: str = "", role: str = "owner") -> Client:
        with database.database() as db:
            tenants.create_user(db, name, PASSWORD)
            if tenant:
                db.execute("INSERT INTO members VALUES(?,?,?)", (tenant, name, role))
            else:
                tenants.create_tenant(db, name, name, "active")
        return Client(http, security.create_token(name, 1), tenant or name)

    return make


@pytest.fixture
def owner(sign_up: SignUp) -> Client:
    return sign_up("olga")


@pytest.fixture
def shop(owner: Client) -> str:
    """An app of olga's with two versions."""
    assert "result" in owner.deploy("shop", {"index.html": "one", "old.css": "x"})
    assert "result" in owner.deploy("shop", {"index.html": "two", "new.css": "x"})
    return "shop"


__all__ = ["Client", "Docker", "SignUp", "pack", "previews"]
