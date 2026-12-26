"""The outer layer: headers, limits, static files and the public address."""

import asyncio
import io
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from conftest import Client, Docker
from fastapi.testclient import TestClient

from cheesecake import streaming
from cheesecake.config import settings
from cheesecake.main import create_app
from cheesecake.services import proxy


@pytest.fixture
def portal(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(settings, "domain", "example.org")
    monkeypatch.setattr(settings, "portal", "portal")
    return "portal.example.org"


def test_headers(http: TestClient) -> None:
    page = http.get("/")
    assert "Cheesecake" in page.text
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert page.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in page.headers
    missing = http.get("/api/nothing")
    assert missing.status_code == 404 and "error" in missing.json()
    assert http.get("/../../etc/passwd").status_code == 404


def test_large_requests(anyone: Client) -> None:
    big = {"user": "x" * 2_000_000, "password": "x"}
    assert anyone.post("/login", big).status_code == 413
    chunks = (b"x" * 100_000 for _ in range(20))
    assert anyone.request("POST", "/login", content=chunks).status_code in (400, 413)


def test_bad_json(anyone: Client) -> None:
    assert anyone.request("POST", "/login", content=b"{").status_code == 400
    assert "JSON object" in anyone.post("/login", ["list"]).json()["error"]
    assert "JSON object" in anyone.post("/login").json()["error"]
    assert anyone.post("/login", {"user": "x"}).json() == {"error": "password: Field required"}


def test_errors_hide_details(
    owner: Client, monkeypatch: pytest.MonkeyPatch, http: TestClient
) -> None:
    monkeypatch.setattr("cheesecake.services.apps.container_states", lambda: 1 / 0)
    quiet = TestClient(http.app, raise_server_exceptions=False)
    answer = quiet.get("/api/apps", headers=owner.headers)
    assert answer.status_code == 500
    assert "ZeroDivision" not in answer.text and "journalctl" in answer.json()["error"]


def test_only_our_proxy_may_name_the_visitor(portal: str, http: TestClient) -> None:
    def address(client: TestClient, host: str) -> str:
        headers = {"Host": host, "X-Real-IP": "203.0.113.9"}
        code = client.post("/api/device", json={"host": "x"}, headers=headers).json()["code"]
        from cheesecake.routers import accounts

        return accounts.login_requests.find(code).address

    local = TestClient(http.app, client=("127.0.0.1", 5000))
    outside = TestClient(http.app, client=("192.168.1.20", 5000))
    assert address(local, portal) == "203.0.113.9"
    assert address(local, "192.168.1.5:7070") == "127.0.0.1"
    assert address(outside, portal) == "192.168.1.20"
    assert "strict-transport-security" in local.get("/", headers={"Host": portal}).headers


def test_uploads_through_the_portal_stay_under_cloudflares_limit(
    portal: str, owner: Client, http: TestClient
) -> None:
    local = TestClient(http.app, client=("127.0.0.1", 5000))
    through = local.get("/api/me", headers={**owner.headers, "Host": portal}).json()
    assert through["max_upload"] == 95 * 1024 * 1024
    assert owner.get("/me").json()["max_upload"] == 300 * 1024 * 1024


def test_proxy_config(portal: str) -> None:
    text = proxy.render_config([("shop", 9001), ("portal", 9002)])
    assert "server_name shop.example.org;" in text and "127.0.0.1:9001" in text
    assert "127.0.0.1:7070" in text and "9002" not in text, "no app can take the portal's name"
    assert "$" in text and "$port" not in text and "$$" not in text


def test_public_addresses(portal: str, shop: str, owner: Client, docker: Docker) -> None:
    config = settings.data / "proxy" / "nginx.conf"
    assert owner.get("/apps/shop").json()["url"] == "https://shop.example.org"
    assert "shop.example.org" in config.read_text()
    assert owner.post("/apps/shop/public", {"public": False}).json() == {"url": None}
    assert "shop.example.org" not in config.read_text()
    assert "cheesecake-proxy" in docker.containers


def test_downloading_ch(anyone: Client, tmp_path: Path) -> None:
    headers = {"Host": "portal.example.org", "X-Forwarded-Proto": "https"}
    script = anyone.http.get("/install", headers=headers).text
    assert 'curl -fsSL "https://portal.example.org/cli"' in script
    program = anyone.http.get("/cli", headers=headers).content
    names = zipfile.ZipFile(io.BytesIO(program)).namelist()
    assert "__main__.py" in names
    (tmp_path / "ch").write_bytes(program)
    command = [sys.executable, "-I", str(tmp_path / "ch"), "--version"]
    assert subprocess.run(command, capture_output=True, text=True).stdout.startswith("ch ")
    assert anyone.http.get("/install", headers={"Host": 'x";rm'}).status_code == 400


def test_quiet_streams_send_a_sign_of_life(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(streaming, "QUIET_SECONDS", 0.05)

    async def collect(ping: bool) -> bytes:
        command = ["sh", "-c", "echo one; sleep 0.3; echo two"]
        return b"".join([chunk async for chunk in streaming._command_output(command, ping)])

    assert asyncio.run(collect(False)) == b"one\ntwo\n"
    with_pings = asyncio.run(collect(True))
    assert b"\0" in with_pings and with_pings.replace(b"\0", b"") == b"one\ntwo\n"


def test_the_server_starts_without_a_dashboard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """For development, where Vite serves it."""
    monkeypatch.setattr(settings, "web", tmp_path / "missing")
    assert TestClient(create_app()).get("/").status_code == 404
