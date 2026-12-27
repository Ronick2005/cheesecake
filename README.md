<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/ch-logo-on-dark.svg">
  <img src="docs/brand/ch-logo.svg" alt="ch" width="180">
</picture>

# Cheesecake

A small deployment platform for your own server, in the spirit of Azure: sign in, pick a tenant, and
deploy apps from GitHub, a folder or the terminal. Every app gets its own container, address,
settings, version history and health checks.

![The dashboard: one slice of cake per app](docs/home.png)

## Install or update the server

You need Ubuntu or Debian with Docker. On the server, run:

```sh
curl -fL https://github.com/Ronick2005/cheesecake/releases/latest/download/cheesecake-install.sh -o cheesecake-install.sh
sudo bash cheesecake-install.sh your.domain --portal
```

The domain is optional. With one, public apps open at `https://APP.your.domain`, and `--portal` puts
the dashboard at `https://portal.your.domain`. Both need a Cloudflare tunnel, see
[going online](docs/going-online.md). For GitHub, Google and lost phones, see [signing in](docs/sign-in.md).

Running the script again updates Cheesecake. Accounts, apps and settings stay, and if the new version
does not start, the previous one is put back. The first run also carries over a version 1 server.

The script comes from the newest release. You can also build it yourself with `installer/build.sh`.

## Install `ch` on your computers

```sh
uv tool install "https://github.com/Ronick2005/cheesecake/archive/refs/heads/main.zip#subdirectory=cli"
ch login
```

This works the same on Mac, Linux and Windows. See [cli/README.md](cli/README.md) for the commands.

## How the repository is organised

| Folder | What it is | Built with |
|---|---|---|
| [`frontend/`](frontend) | The dashboard | React, TypeScript, Vite, TanStack Query |
| [`backend/`](backend) | The API, and everything that talks to Docker, GitHub and nginx | Python, FastAPI, SQLite |
| [`cli/`](cli) | The `ch` command | Python, standard library only |
| [`installer/`](installer) | Packs all of it into one script | Bash |
| [`docs/`](docs) | [Architecture](docs/architecture.md), [design rules](docs/design.md), [going online](docs/going-online.md), [signing in](docs/sign-in.md) | |

## Work on it

You need [uv](https://docs.astral.sh/uv/), Node.js 22 or newer, and Docker.

```sh
uv sync --all-packages
(cd frontend && npm ci)

# The API on port 7070, with its data in a folder of its own
export CHEESECAKE_DATA=$PWD/.data CHEESECAKE_BIND=127.0.0.1
uv run cheesecake adduser me --admin
uv run cheesecake serve

# In another terminal: the dashboard with live reload
cd frontend && npm run dev
```

Before you push, run what GitHub also runs:

```sh
uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm test
```

After changing a request or response in `backend/src/cheesecake/schemas.py`, run
`npm run generate-api` in `frontend/`. TypeScript then points at every place that has to follow.

To publish a version, change the number in `backend/src/cheesecake/__init__.py` and
`cli/src/cheesecake_cli/__init__.py`, and push to `main`. GitHub then tests it and publishes a release
with the installer.
