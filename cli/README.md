<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Ronick2005/cheesecake/main/docs/brand/ch-logo-on-dark.svg">
  <img src="https://raw.githubusercontent.com/Ronick2005/cheesecake/main/docs/brand/ch-logo.svg" alt="ch" width="180">
</picture>

# ch

Deploy apps to a [Cheesecake](https://github.com/Ronick2005/cheesecake) server from your terminal.

```sh
uv tool install "https://github.com/Ronick2005/cheesecake/archive/refs/heads/main.zip#subdirectory=cli"
ch login
```

| Command | What it does |
|---|---|
| `ch up` | Deploy the current folder. `--preview` tries it at its own address first |
| `ch connect OWNER/REPO -b main -b dev` | Deploy branches now and on every push |
| `ch deploy`, `ch disconnect` | Deploy the newest commit, or stop following the branch |
| `ch list`, `ch logs -f`, `ch history` | See your apps, their output and their versions |
| `ch rollback --to 12` | Make another version live |
| `ch env set KEY=value`, `ch env import .env` | Change settings. The app restarts |
| `ch start`, `ch stop`, `ch restart`, `ch delete APP` | Look after an app |
| `ch public on`, `ch public off` | Open or close its public address |
| `ch tenant list`, `use`, `create`, `invite` | Work with tenants |
| `ch user list`, `add`, `remove` | Manage users, for server admins |

`ch COMMAND --help` explains each one. The folder you deploy remembers its app in `.ch.json`.
Files named `.env` are never uploaded.

For scripts, set `CH_SERVER`, `CH_TOKEN` (from `ch token`) and, if you have several, `CH_TENANT`.
