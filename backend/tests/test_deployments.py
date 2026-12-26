import json

import pytest
from conftest import Client, Docker, pack

from cheesecake.config import settings
from cheesecake.services import deployments


def test_deploying_shows_progress_and_the_result(owner: Client, docker: Docker) -> None:
    answer = owner.request(
        "POST", "/apps/shop/deploy", content=pack({"index.html": "hi"}), params={"note": "a  b"}
    )
    lines = [json.loads(line) for line in answer.text.splitlines()]
    assert {"log": "Detected: static site"} in lines
    assert lines[-1]["result"]["deployment"] == 1
    app = owner.get("/apps/shop").json()
    assert (app["status"], app["deployment"], app["note"]) == ("running", 1, "a b")
    assert docker.containers["lab-shop"]["image"] == "lab/shop:1"


def test_the_old_version_comes_back_after_a_crash(shop: str, owner: Client, docker: Docker) -> None:
    answer = owner.deploy("shop", {"index.html": "CRASH"})
    assert "crashed" in answer["error"] and "put back" in answer["error"]
    assert docker.containers["lab-shop"] == {
        "state": "running",
        "image": "lab/shop:2",
        "env": "PORT=80\n",
    }
    assert "lab/shop:3" not in docker.state["images"]
    assert owner.get("/apps/shop").json()["deployment"] == 2
    log = owner.get("/apps/shop/deployments/3").json()
    assert log["status"] == "failed" and "crashed" in log["log"]


def test_a_failed_build_leaves_the_app_alone(shop: str, owner: Client, docker: Docker) -> None:
    before = docker.containers["lab-shop"]
    answer = owner.deploy("shop", {"Dockerfile": "FROM x\nEXPOSE 80\nRUN FAIL"})
    assert answer == {"error": "Build failed. The app that was running is untouched."}
    assert docker.containers["lab-shop"] == before


def test_nothing_is_left_on_disk(shop: str, owner: Client) -> None:
    owner.deploy("shop", {"index.html": "CRASH"})
    assert not list(settings.data.glob("tmp*"))


def test_settings_restart_the_app_with_the_same_version(
    shop: str, owner: Client, docker: Docker
) -> None:
    assert owner.post("/apps/shop/env", {"set": {"A": "x=1"}}).status_code == 200
    assert docker.containers["lab-shop"]["env"] == "PORT=80\nA=x=1\n"
    assert owner.post("/apps/shop/env", {"unset": ["A"]}).status_code == 200
    assert owner.get("/apps/shop/env").json() == {}
    assert owner.post("/apps/shop/port", {"port": 8080}).status_code == 200
    assert docker.containers["lab-shop"]["env"] == "PORT=8080\n"


@pytest.mark.parametrize("name", ["1A", "A B", "", "A\nB"])
def test_bad_setting_names(shop: str, owner: Client, name: str) -> None:
    answer = owner.post("/apps/shop/env", {"set": {name: "1"}})
    assert answer.status_code == 400
    assert "KEY=value" in answer.json()["error"]


@pytest.mark.parametrize("port", ["80", 0, 65536, None, 8.5])
def test_bad_ports(shop: str, owner: Client, port: object) -> None:
    assert owner.post("/apps/shop/port", {"port": port}).status_code == 400


def test_rolling_back(shop: str, owner: Client, docker: Docker) -> None:
    assert owner.post("/apps/shop/rollback", {}).json()["deployment"] == 1
    assert docker.containers["lab-shop"]["image"] == "lab/shop:1"
    assert owner.post("/apps/shop/rollback", {}).status_code == 404
    assert owner.post("/apps/shop/rollback", {"id": 2}).json()["deployment"] == 2
    assert [v["status"] for v in owner.get("/apps/shop/history").json()] == ["live", "ok"]


def test_old_images_are_removed(shop: str, owner: Client, docker: Docker) -> None:
    for n in range(5):
        owner.deploy("shop", {"index.html": str(n)})
    assert len(docker.state["images"]) == deployments.KEEP_IMAGES
    assert owner.get("/apps/shop/history").json()[-1]["status"] == "expired"


def test_changes_between_versions(shop: str, owner: Client) -> None:
    changes = owner.get("/apps/shop/deployments/2/changes").json()
    assert changes["since"] == 1
    assert (changes["added"], changes["changed"], changes["removed"]) == (
        ["new.css"],
        ["index.html"],
        ["old.css"],
    )


def test_previews(shop: str, owner: Client, docker: Docker) -> None:
    assert owner.deploy("another", preview=1)["status"] == 400, "nothing to preview yet"
    shown = owner.post("/apps/shop/preview", {"id": 1}).json()
    assert shown["id"] == 1 and shown["port"] != owner.get("/apps/shop").json()["port"]
    assert docker.containers["lab-shop-preview"]["image"] == "lab/shop:1"
    assert docker.containers["lab-shop"]["image"] == "lab/shop:2", "the live app stays"
    assert owner.deploy("shop", {"index.html": "three"}, preview=1)["result"]["preview"] is True
    assert owner.get("/apps/shop").json()["deployment"] == 2
    owner.post("/apps/shop/rollback", {"id": 3})
    assert "lab-shop-preview" not in docker.containers, "going live closes its preview"


def test_deleting_removes_everything(shop: str, owner: Client, docker: Docker) -> None:
    owner.post("/apps/shop/preview", {"id": 1})
    assert owner.delete("/apps/shop").status_code == 200
    assert docker.containers == {} and docker.state["images"] == {}
    assert ["volume", "rm", "lab-shop-data"] in docker.state["calls"]
    assert owner.get("/apps/shop").status_code == 404


def test_limits(owner: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tenant_max_apps", 1)
    assert "result" in owner.deploy("shop")
    assert owner.deploy("blog")["status"] == 403
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    assert owner.deploy("shop")["status"] == 413


@pytest.mark.parametrize("name", ["ab", "Shop", "1shop", "shop-prev", "shop-preview", "portal"])
def test_app_names(owner: Client, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setattr(settings, "portal", "portal")
    assert owner.deploy(name)["status"] == 400


def test_recovering_from_a_restart_in_the_middle(shop: str, owner: Client, docker: Docker) -> None:
    from cheesecake.database import database
    from cheesecake.services.docker import docker as run

    run("rename", "lab-shop", "lab-shop-prev")
    with database() as db:
        db.execute("UPDATE deployments SET status='building' WHERE id=2")
    deployments.recover()
    assert "lab-shop" in docker.containers
    assert owner.get("/apps/shop/deployments/2").json()["status"] == "failed"
