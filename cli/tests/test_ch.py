"""Runs the installed ch command against a tiny pretend server. Works on Mac, Linux and Windows."""

import io
import json
import os
import subprocess
import sys
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

TENANT = {"slug": "team", "name": "Team", "status": "active", "role": "owner"}
ME = {"user": "dev", "admin": False, "max_upload": 10**8, "tenants": [TENANT]}


class Server(HTTPServer):
    """Remembers requests, and answers from a table or with something sensible."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.requests = []
        self.replies = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle_any(self):
        body = self.rfile.read(int(self.headers["Content-Length"] or 0))
        request = {
            "method": self.command,
            "path": self.path,
            "headers": dict(self.headers),
            "body": body,
        }
        self.server.requests.append(request)
        path = self.path.split("?")[0]
        status, reply = self.server.replies.get(f"{self.command} {path}", (404, {"error": "?"}))
        if callable(reply):
            status, reply = reply(request)
        self.send_response(status)
        self.end_headers()
        self.wfile.write(reply if isinstance(reply, bytes) else json.dumps(reply).encode())

    do_GET = do_POST = do_DELETE = handle_any


@pytest.fixture
def server():
    server = Server()
    server.replies["GET /api/me"] = (200, ME)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "My Shop"
    files = {
        "index.html": "<h1>hi</h1>",
        "css/a b.css": "b{}",
        "start.sh": "#!/bin/sh\n",
        ".env": "SECRET=1",
        "node_modules/x.js": "1",
    }
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return folder


@pytest.fixture
def ch(server, project, tmp_path):
    home = tmp_path / "home"
    home.mkdir()

    def run(*args, code=0, typed="", **more):
        env = {
            **os.environ,
            "CH_SERVER": f"http://127.0.0.1:{server.server_port}",
            "CH_TOKEN": "t",
            "CH_TENANT": "team",
            "HOME": str(home),
            "USERPROFILE": str(home),
            "NO_PROXY": "*",
            **more,
        }
        command = [sys.executable, "-m", "cheesecake_cli.main", *args]
        result = subprocess.run(
            command, env=env, cwd=project, input=typed.encode(), capture_output=True, check=False
        )
        output = (result.stdout + result.stderr).decode(errors="replace")
        assert result.returncode == code, output
        return output

    return run


def lines(*messages):
    return b"".join(json.dumps(m).encode() + b"\n" for m in messages)


def test_version(ch):
    assert ch("--version").startswith("ch ")


def test_whoami(ch, server):
    assert "tenant team" in ch("whoami")
    headers = server.requests[0]["headers"]
    assert headers["User-Agent"].startswith("cheesecake-ch/"), "Cloudflare refuses the default"
    assert headers["Authorization"] == "Bearer t"


def test_deploying_a_folder(ch, server, project):
    server.replies["POST /api/apps/my-shop/deploy"] = (
        200,
        lines(
            {"log": "Detected: static site ✓ தமிழ்"},
            {"ping": 1},
            {"result": {"deployment": 7, "port": 9001, "url": "https://shop.example.org"}},
        ),
    )
    output = ch("up", "-m", "First & best")
    assert "https://shop.example.org" in output and "SECRET" not in output
    request = server.requests[-1]
    assert "First%20%26%20best" in request["path"]
    assert request["headers"]["X-Tenant"] == "team"
    with tarfile.open(fileobj=io.BytesIO(request["body"])) as tar:
        sent = {member.name[2:]: member.mode for member in tar if member.isfile()}
    assert set(sent) == {"index.html", "css/a b.css", "start.sh"}
    if os.name == "nt":
        assert sent["start.sh"] & 0o100, "scripts must stay executable from Windows"
    assert json.loads((project / ".ch.json").read_text()) == {"app": "my-shop"}


def test_a_failed_deployment(ch, server, project):
    reply = lines({"log": "building"}, {"error": "Build failed."})
    server.replies["POST /api/apps/my-shop/deploy"] = (200, reply)
    assert "Deployment failed: Build failed." in ch("up", code=1)
    assert not (project / ".ch.json").exists()


def test_a_connection_that_breaks(ch, server):
    server.replies["POST /api/apps/my-shop/deploy"] = (200, lines({"log": "building"}))
    assert "ch history -a my-shop" in ch("up", code=1)


def test_logs_leave_out_the_signs_of_life(ch, server):
    text = "line one\n".encode() + b"\0" + "வணக்கம்\n".encode()
    server.replies["GET /api/apps/shop/logs"] = (200, text)
    output = ch("logs", "-a", "shop")
    assert "line one" in output and "\0" not in output


def test_settings(ch, server, project):
    server.replies["GET /api/apps/shop/env"] = (200, {"B": "2", "A": None})
    assert ch("env", "list", "-a", "shop").split("\n")[0].startswith("A  (value hidden")
    server.replies["POST /api/apps/shop/env"] = (200, {"ok": True, "notes": []})
    ch("env", "set", "URL=a=b", "-a", "shop")
    assert json.loads(server.requests[-1]["body"]) == {"set": {"URL": "a=b"}}
    (project / "my.env").write_text("export A='x y' # note\n\n# no\nB=2 # two\n")
    ch("env", "import", "my.env", "-a", "shop")
    assert json.loads(server.requests[-1]["body"]) == {"set": {"A": "x y", "B": "2"}}
    ch("env", "set", "oops", "-a", "shop", code=1)


def test_the_folder_knows_its_app(ch, server, project):
    assert "Which app?" in ch("history", code=1)
    (project / ".lab.json").write_text('{"app": "older"}')
    server.replies["GET /api/apps/older/history"] = (200, [])
    assert "VERSION" in ch("history")


def test_messages_from_the_server(ch, server):
    server.replies["GET /api/apps"] = (403, {"error": "The tenant is suspended."})
    assert ch("list", code=1).strip() == "Error: The tenant is suspended."
    server.replies["GET /api/apps"] = (502, b"<html>")
    assert "off or restarting" in ch("list", code=1)
    assert "Cannot reach" in ch("list", code=1, CH_SERVER="http://127.0.0.1:9")


def test_deleting_asks_first(ch, server):
    server.replies["DELETE /api/apps/shop"] = (200, {"ok": True})
    assert "Cancelled." in ch("delete", "shop", typed="nope\n", code=1)
    assert not server.requests
    assert "Deleted shop." in ch("delete", "shop", typed="shop\n")


def test_connecting_branches(ch, server):
    server.replies.update(
        {
            "POST /api/repos/check": (
                200,
                {
                    "repo": "acme/Shop",
                    "needs_key": False,
                    "default": "main",
                    "branches": ["main", "dev/x"],
                },
            ),
            "POST /api/repos/deploy": (200, {"apps": []}),
        }
    )
    ch("connect", "acme/shop", "-b", "dev/x", "-b", "main")
    sent = json.loads(server.requests[-1]["body"])["branches"]
    assert sent == [
        {"branch": "dev/x", "name": "shop-dev-x"},
        {"branch": "main", "name": "shop"},
    ]


def test_a_private_repository_needs_its_key(ch, server):
    locked = {
        "repo": "acme/shop",
        "needs_key": True,
        "public_key": "ssh-ed25519 AAAA",
        "add_url": "https://github.com/acme/shop/settings/keys/new",
    }
    server.replies["POST /api/repos/check"] = (200, locked)
    output = ch("connect", "acme/shop", code=1)
    assert "ssh-ed25519 AAAA" in output and "/settings/keys/new" in output


def test_login_in_the_browser(ch, server, tmp_path):
    server.replies.update(
        {
            "POST /api/device": (200, {"code": "ABCD-EFGH", "secret": "s"}),
            "POST /api/device/poll": (
                200,
                {"pending": False, "token": "lab_new", "user": "dev"},
            ),
        }
    )
    output = ch("login", DISPLAY="", WAYLAND_DISPLAY="", BROWSER="true")
    assert "/#/device/ABCD-EFGH" in output and "Logged in as dev" in output
    saved = Path(tmp_path, "home", ".ch", "config.json")
    assert json.loads(saved.read_text())["token"] == "lab_new"
    if os.name != "nt":
        assert saved.stat().st_mode & 0o777 == 0o600


def test_risky_changes_ask_for_a_code(ch, server):
    needs_code = {"error": "Confirm that it is you.", "needs_code": True}
    confirmed = []

    def confirm(request):
        confirmed.append(json.loads(request["body"])["code"])
        return 200, {"ok": True}

    def token(request):
        return (200, {"token": "chk_new"}) if confirmed else (403, needs_code)

    server.replies["POST /api/token"] = (0, token)
    server.replies["POST /api/session/confirm"] = (0, confirm)
    assert "Error: Confirm that it is you." in ch("token", "ci", code=1)
    output = ch("token", "ci", "--rights", "read", "--days", "7", typed="123456\n")
    assert "chk_new" in output and confirmed == ["123456"]
    wish = json.loads(server.requests[-1]["body"])
    assert wish == {"name": "ci", "tenant": "team", "rights": "read", "days": 7}
