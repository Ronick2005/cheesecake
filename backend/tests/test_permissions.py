"""Who may do what. Strangers must not even learn that an app exists."""

import pytest
from conftest import Client, Docker, SignUp

CHANGES = [
    ("POST", "/apps/shop/stop", None),
    ("POST", "/apps/shop/env", {"set": {"A": "1"}}),
    ("POST", "/apps/shop/port", {"port": 81}),
    ("POST", "/apps/shop/public", {"public": False}),
    ("POST", "/apps/shop/rollback", {}),
    ("POST", "/apps/shop/preview", {"id": 1}),
    ("DELETE", "/apps/shop/preview", None),
    ("POST", "/apps/shop/dockerfile", {"text": ""}),
    ("POST", "/apps/shop/source", {"auto": False}),
    ("DELETE", "/apps/shop/source", None),
    ("POST", "/apps/shop/source/deploy", None),
    ("DELETE", "/apps/shop", None),
]
VIEWS = [
    "", "/env", "/logs", "/history", "/stats", "/health", "/dockerfile",
    "/deployments/1", "/deployments/1/changes",
]  # fmt: skip


@pytest.fixture(autouse=True)
def domain(monkeypatch: pytest.MonkeyPatch) -> None:
    from cheesecake.config import settings

    monkeypatch.setattr(settings, "domain", "example.org")


@pytest.mark.parametrize(("method", "path", "body"), CHANGES)
def test_changes(
    shop: str, sign_up: SignUp, docker: Docker, method: str, path: str, body: dict | None
) -> None:
    before = docker.containers["lab-shop"]
    reader, stranger = sign_up("rita", tenant="olga", role="reader"), sign_up("stan")
    assert reader.request(method, path, json=body).status_code == 403
    assert stranger.request(method, path, json=body).status_code == 404
    assert docker.containers["lab-shop"] == before


@pytest.mark.parametrize("path", VIEWS)
def test_views(shop: str, sign_up: SignUp, anyone: Client, path: str) -> None:
    assert sign_up("rita", tenant="olga", role="reader").get("/apps/shop" + path).status_code == 200
    assert sign_up("stan").get("/apps/shop" + path).status_code == 404
    assert anyone.get("/apps/shop" + path).status_code == 401


def test_deploying(shop: str, sign_up: SignUp) -> None:
    assert sign_up("rita", tenant="olga", role="reader").deploy("shop")["status"] == 403
    assert sign_up("ravi", tenant="olga", role="reader").deploy("another")["status"] == 403
    assert sign_up("stan").deploy("shop")["status"] == 409, "the name is taken"
    assert "result" in sign_up("carl", tenant="olga", role="contributor").deploy("shop")


def test_readers_do_not_see_secrets(shop: str, owner: Client, sign_up: SignUp) -> None:
    owner.post("/apps/shop/env", {"set": {"SECRET": "s3"}})
    reader = sign_up("rita", tenant="olga", role="reader")
    assert reader.get("/apps/shop/env").json() == {"SECRET": None}
    assert owner.get("/apps/shop/env").json() == {"SECRET": "s3"}


def test_the_tenant_header_does_not_open_doors(shop: str, sign_up: SignUp) -> None:
    stranger = sign_up("stan")
    stranger.headers["X-Tenant"] = "olga"
    for path in ("/apps", "/deployments", "/tenants/olga", "/tenants/olga/activity"):
        assert stranger.get(path).status_code == 404
    assert stranger.post("/repos/check", {"repo": "a/b"}).status_code == 404


def test_members(owner: Client, sign_up: SignUp) -> None:
    carl = sign_up("carl", tenant="olga", role="contributor")
    assert carl.post("/tenants/olga/invites", {"role": "owner"}).status_code == 403
    assert carl.post("/tenants/olga/members/carl", {"role": "owner"}).status_code == 403
    assert owner.delete("/tenants/olga/members/olga").status_code == 409, "the last owner stays"
    assert owner.post("/tenants/olga/members/olga", {"role": "reader"}).status_code == 409
    assert carl.delete("/tenants/olga/members/carl").status_code == 200, "anyone may leave"
    assert carl.get("/tenants/olga").status_code == 404


def test_only_admins_run_the_server(owner: Client, admin_client: Client) -> None:
    for method, path in [
        ("GET", "/admin"),
        ("GET", "/users"),
        ("DELETE", "/users/chef"),
        ("POST", "/admin/users/chef/password"),
    ]:
        assert owner.request(method, path).status_code == 403
    assert owner.post("/admin/tenants/olga", {"status": "active"}).status_code == 403
    assert admin_client.get("/admin").json()["host"]["disk_total"] > 0


def test_a_suspended_tenant(shop: str, owner: Client, admin_client: Client, docker: Docker) -> None:
    assert admin_client.post("/admin/tenants/olga", {"status": "suspended"}).status_code == 200
    assert docker.containers["lab-shop"]["state"] == "exited"
    assert owner.get("/apps/shop").json()["status"] == "stopped"
    assert owner.post("/apps/shop/start").status_code == 403
    assert owner.deploy("shop")["status"] == 403
    admin_client.post("/admin/tenants/olga", {"status": "active"})
    assert docker.containers["lab-shop"]["state"] == "running"
