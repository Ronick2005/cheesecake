"""The command line itself."""

import argparse
import sys
from typing import Callable

from . import __version__, account, apps, deploying
from .api import Refused

Command = Callable[[argparse.Namespace], None]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ch", description="Deploy apps to your own server.")
    parser.add_argument("--version", action="version", version=f"ch {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="command", required=True)

    def add(name: str, run: Command, text: str, app: bool = False) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        if app:
            help_text = "app name (default: the app of this folder)"
            command.add_argument("-a", "--app", help=help_text)
        return command

    port_help = "port the app listens on inside its container"

    c = add("login", account.login, "sign in to the server")
    c.add_argument("server", nargs="?")
    c.add_argument("-u", "--username", help="type a password here instead of using the browser")
    add("logout", account.logout, "sign out")
    add("whoami", account.whoami, "show the signed-in user")
    add("passwd", account.passwd, "change your password")
    c = add("token", account.token, "create a token for scripts, for the current tenant only")
    c.add_argument("name", nargs="?", default="ch token", help="to recognize it by")
    c.add_argument("--rights", choices=["read", "deploy", "manage"], default="deploy")
    c.add_argument("--days", type=int, default=90, help="how long it lasts, up to 365")
    add("dashboard", account.dashboard, "open the dashboard in your browser")
    c = add("tenant", account.tenant, "list, switch or create tenants, or invite someone")
    c.add_argument("op", choices=["list", "use", "create", "invite"])
    c.add_argument("name", nargs="?")
    c.add_argument("--role", choices=["owner", "contributor", "reader"], default="contributor")

    c = add("up", deploying.up, "deploy a folder")
    c.add_argument("path", nargs="?", default=".")
    c.add_argument("-n", "--name", help="app name; use another name for a separate deployment")
    c.add_argument("-m", "--message", help="what changed (default: your latest Git commit message)")
    preview_help = "try this version at its own address without touching the live one"
    c.add_argument("--preview", action="store_true", help=preview_help)
    c.add_argument("-p", "--port", type=int, help=port_help)
    c = add("connect", deploying.connect, "deploy a GitHub repository now and on every push")
    c.add_argument("repo", metavar="OWNER/REPO")
    c.add_argument("-b", "--branch", action="append", help="repeat for more branches, one app each")
    c.add_argument("-n", "--name", help="app name (default: the repository's name)")
    c.add_argument("--folder", help="folder of the project inside the repository")
    c.add_argument("-p", "--port", type=int, help=port_help)
    c.add_argument("--env-file", help="a .env file with the first settings")
    c.add_argument("--dockerfile", help="use this Dockerfile instead of the repository's own")
    add("deploy", deploying.deploy, "deploy the newest commit of a connected app", app=True)
    add("disconnect", deploying.disconnect, "stop deploying on push", app=True)

    add("list", apps.list_apps, "list your apps")
    c = add("logs", apps.logs, "show app output", app=True)
    c.add_argument("-n", "--lines", type=int, default=100)
    c.add_argument("-f", "--follow", action="store_true")
    for verb in ("start", "stop", "restart"):
        add(verb, apps.run_action, f"{verb} an app", app=True)
    c = add("env", apps.env, "list, set, unset or import environment variables", app=True)
    c.add_argument("op", choices=["list", "set", "unset", "import"])
    c.add_argument("vars", nargs="*", metavar="KEY=value or a .env file")
    c = add("public", apps.public, "turn an app's public internet address on or off", app=True)
    c.add_argument("op", choices=["on", "off"])
    add("history", apps.history, "list an app's versions", app=True)
    c = add("rollback", apps.rollback, "switch to another version", app=True)
    c.add_argument("--to", type=int, metavar="VERSION")
    c = add("delete", apps.delete, "delete an app and its data")
    c.add_argument("app")
    c.add_argument("-y", "--yes", action="store_true")

    c = add("user", account.user, "manage users (server admin)")
    c.add_argument("op", choices=["list", "add", "remove"])
    c.add_argument("name", nargs="?")
    c.add_argument("--admin", action="store_true")
    return parser


def main() -> None:
    for output in (sys.stdout, sys.stderr):  # Windows terminals may not know every character
        if hasattr(output, "reconfigure"):
            output.reconfigure(errors="replace")
    args = build_parser().parse_args()
    try:
        args.run(args)
    except Refused as refusal:
        sys.exit(f"Error: {refusal}")
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")


if __name__ == "__main__":
    main()
