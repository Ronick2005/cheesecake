"""The command on the server itself.

cheesecake serve               run the server
cheesecake adduser NAME        create a user, or reset an existing user's password
cheesecake reset-two-step NAME  for someone who lost their authenticator app and codes
cheesecake has-users           exit code 0 if there is a user
cheesecake openapi             print the API description, for generating the TypeScript types
"""

import argparse
import getpass
import json
import logging
import os
import sys

from .config import settings
from .database import database, migrate, value
from .errors import ApiError
from .services import audit, sessions, tenants, two_step


def serve() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    # One process on purpose: progress, locks and limits live in memory (see runtime.py).
    uvicorn.run(
        "cheesecake.main:app",
        host=settings.bind,
        port=settings.port,
        workers=1,
        access_log=False,  # middleware.py logs the visitor's real address instead
        proxy_headers=False,
        server_header=False,
        log_config=None,
        timeout_graceful_shutdown=5,
    )


def add_user(name: str, admin: bool) -> None:
    migrate()
    password = getpass.getpass(f"Password for {name} (10+ characters): ")
    if password != getpass.getpass("Again: "):
        sys.exit("Passwords do not match.")
    try:
        with database() as db:
            exists = tenants.user_exists(db, name)
            if not exists:
                tenants.create_user(db, name, password, admin)
            if not value(db, "SELECT 1 FROM members WHERE user=?", name):
                tenants.create_tenant(db, name, name, "active")
        if exists:
            tenants.set_password(name, password)
            if admin:
                with database() as db:
                    db.execute("UPDATE users SET admin=1 WHERE name=?", (name,))
    except ApiError as e:
        sys.exit(str(e))
    print(f"Saved user {name}.")


def reset_two_step(name: str) -> None:
    migrate()
    with database() as db:
        if not tenants.user_exists(db, name):
            sys.exit(f"No user called '{name}'.")
        two_step.remove(db, name)
        sessions.end_all(db, name)
        visit = audit.Visit("this server", "cheesecake command")
        audit.record(db, name, visit, "The second step was removed on the server", serious=True)
    print(f"{name} is signed out, and sets up a new authenticator app at the next sign-in.")


def has_users() -> None:
    migrate()
    with database() as db:
        sys.exit(0 if value(db, "SELECT 1 FROM users") else 1)


def print_openapi() -> None:
    from .main import app

    print(json.dumps(app.openapi(), indent=2))


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(prog="cheesecake", description="The Cheesecake server.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="run the server")
    commands.add_parser("has-users", help="exit with 0 if there is a user")
    commands.add_parser("openapi", help="print the API description")
    adduser = commands.add_parser("adduser", help="create a user or reset a password")
    adduser.add_argument("name")
    adduser.add_argument("--admin", action="store_true")
    reset = commands.add_parser("reset-two-step", help="remove a lost authenticator app")
    reset.add_argument("name")
    args = parser.parse_args()
    if args.command == "serve":
        serve()
    elif args.command == "has-users":
        has_users()
    elif args.command == "reset-two-step":
        reset_two_step(args.name)
    elif args.command == "openapi":
        print_openapi()
    else:
        add_user(args.name, args.admin)
