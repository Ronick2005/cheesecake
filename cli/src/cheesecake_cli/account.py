"""Signing in, tenants and users."""

import os
import re
import socket
import sys
import time
import webbrowser
from argparse import Namespace
from getpass import getpass
from typing import Any, Optional

from . import settings
from .api import call
from .default_server import DEFAULT_SERVER
from .output import table
from .settings import Settings


def _complete_address(server: str) -> str:
    """Add https://, or http:// for addresses that can only be on the home network."""
    server = server.strip().rstrip("/")
    if "://" in server:
        return server
    is_local = re.match(r"(localhost|[\d.]+|[^.:/]+)(:\d+)?$", server)
    return f"{'http' if is_local else 'https'}://{server}"


def _has_screen() -> bool:
    has_display = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    return sys.platform in ("darwin", "win32") or bool(has_display)


def _login_with_browser(server: Settings) -> Any:
    request = call("POST", "/api/device", {"host": socket.gethostname()}, server)
    url = f"{server.server}/#/device/{request['code']}"
    print(f"Sign in or create an account in your browser:\n  {url}")
    print(f"Approve it there if the code is {request['code']}. Waiting...", flush=True)
    if _has_screen():
        webbrowser.open(url)
    while True:
        time.sleep(2)
        answer = call("POST", "/api/device/poll", {"secret": request["secret"]}, server)
        if not answer.get("pending"):
            return answer


def login(args: Namespace) -> None:
    saved = settings.load()
    server = saved.server
    # Moving from an old home network address to the public one happens by itself.
    if not os.environ.get("CH_SERVER") and server.startswith("http://"):
        server = DEFAULT_SERVER if DEFAULT_SERVER.startswith("https://") else server
    fresh = Settings(server=_complete_address(args.server or server))
    if args.username:
        print("Signing in to", fresh.server)
        credentials = {
            "user": args.username,
            "password": getpass("Password: "),
            "terminal": socket.gethostname() or "terminal",
        }
        ticket = call("POST", "/api/login", credentials, fresh)["ticket"]
        code = input("Code from your authenticator app: ")
        answer = call("POST", "/api/login/code", {"ticket": ticket, "code": code}, fresh)
    else:
        answer = _login_with_browser(fresh)
    fresh.token = answer["token"]
    slugs = [t["slug"] for t in call("GET", "/api/me", settings=fresh)["tenants"]]
    fresh.tenant = saved.tenant if saved.tenant in slugs else slugs[0] if slugs else None
    fresh.save()
    print(f"Logged in as {answer['user']}. Tenant: {fresh.tenant or 'none yet'}")
    if len(slugs) > 1:
        print("Switch with: ch tenant use NAME. You are in:", ", ".join(slugs))


def logout(_: Namespace) -> None:
    call("POST", "/api/logout")
    settings.forget()
    print("Logged out.")


def _current_tenant(me: Any) -> Optional[str]:
    return settings.load().tenant or (me["tenants"][0]["slug"] if me["tenants"] else None)


def whoami(_: Namespace) -> None:
    me = call("GET", "/api/me")
    role = " (admin)" if me["admin"] else ""
    tenant_ = _current_tenant(me) or "none"
    print(f"{me['user']}{role} on {settings.load().server}, tenant {tenant_}")


def dashboard(_: Namespace) -> None:
    url = settings.load().server
    print(url)
    webbrowser.open(url)


def passwd(_: Namespace) -> None:
    old = getpass("Current password: ")
    new = getpass("New password (10+ characters): ")
    if new != getpass("Again: "):
        sys.exit("Passwords do not match.")
    call("POST", "/api/passwd", {"old": old, "new": new})
    print("Password changed. You are signed out everywhere else.")


def token(args: Namespace) -> None:
    slug = _current_tenant(call("GET", "/api/me"))
    if not slug:
        sys.exit("You are not in a tenant yet.")
    wish = {"name": args.name, "tenant": slug, "rights": args.rights, "days": args.days}
    print(call("POST", "/api/token", wish)["token"])
    hint = f"Works in {slug} for {args.days} days. Use it as CH_TOKEN, together with CH_SERVER."
    print(hint, file=sys.stderr)


def tenant(args: Namespace) -> None:
    me = call("GET", "/api/me")
    current = _current_tenant(me)
    if args.op == "list":
        rows = [
            ["*" if t["slug"] == current else "", t["slug"], t["name"], t["role"], t["status"]]
            for t in me["tenants"]
        ]
        table(["", "TENANT", "NAME", "ROLE", "STATUS"], rows)
    elif args.op == "invite":
        if not current:
            sys.exit("You are not in a tenant yet.")
        invite = call("POST", f"/api/tenants/{current}/invites", {"role": args.role})
        print(f"Send this link to one person. It makes them a {args.role} in {current}")
        print("and works once, within 7 days:")
        print(f"  {settings.load().server}/#/invite/{invite['code']}")
    elif not args.name:
        sys.exit("Give a tenant name.")
    else:
        slug = args.name
        if args.op == "create":
            slug = call("POST", "/api/tenants", {"name": args.name})["slug"]
        chosen = call("GET", f"/api/tenants/{slug}")
        saved = settings.load()
        saved.tenant = slug
        saved.save()
        print(f"Using tenant {slug}.")
        if chosen["status"] == "pending":
            print("A server admin has to approve it before you can deploy.")


def user(args: Namespace) -> None:
    if args.op == "list":
        users = call("GET", "/api/users")
        table(["USER", "ROLE"], [[u["name"], "admin" if u["admin"] else "user"] for u in users])
    elif not args.name:
        sys.exit("Give a username.")
    elif args.op == "add":
        created = call("POST", "/api/users", {"name": args.name, "admin": args.admin})
        print(f"Created {created['name']}. Temporary password: {created['password']}")
        print("Ask them to run 'ch login' and then 'ch passwd'.")
    else:
        call("DELETE", f"/api/users/{args.name}")
        print(f"Removed {args.name}. Any tenant only they owned is now yours.")
