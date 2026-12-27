# Architecture

```
browser ──┐                       ┌── SQLite     users, tenants, apps, versions
ch ───────┼── HTTPS ── FastAPI ───┼── Docker     builds and runs the apps
          │                       ├── Git        branches of connected repositories
visitors ─┴── tunnel ── nginx ────┴── the apps   one container each
```

## One server process

The server runs as a single process on purpose. The progress of a deployment, the lock that keeps two
people from changing the same app, and the limits on guessing passwords live in memory
(`runtime.py`, `security.py`). A second process would not see them. One process is plenty for a home
server, because the heavy work happens in Docker.

It runs as root, because whoever controls Docker controls the machine anyway. For the same reason,
only people you trust should be contributors.

## A deployment

1. The code arrives as an upload, or as a shallow clone of the connected branch. Links that point
   outside the project are removed.
2. `builds.py` decides how to build it: a Dockerfile from the dashboard, the project's own, or one
   written for Node.js, Python or a static site.
3. Docker builds the image, one at a time.
4. The running container is stopped and renamed, and the new one starts on the same port. If it
   crashes within the first seconds, the old one comes back.
5. The five newest working versions stay, so going back takes seconds.

A preview runs the same way next to the live app, with an empty, temporary `/data`.

After a restart in the middle of a deployment, `recover()` puts everything back in order, and
connected branches are deployed again.

## Pushes from GitHub

The server asks GitHub for the newest commits every 30 seconds with `git ls-remote`. That works behind
a home router and needs no webhook, no app installation and no access token. For a private repository
the server makes a key that can read only that repository. A commit that fails is not tried again.

GitHub's own key is written down in `services/github.py`, so nobody can pose as GitHub when a private
repository is fetched.

## Access

- Every app belongs to a tenant. Readers look, contributors change apps, owners also manage members.
- For people outside a tenant, its apps do not exist: they get "not found", never "not allowed".
- API tokens have a tenant and rights of their own. `Caller` in `dependencies.py` accepts them,
  `CurrentUser` only people, and `ConfirmedUser` only people who typed a code in the last ten minutes.
- [sign-in.md](sign-in.md) explains sessions, the second step, GitHub and Google.

## Behind Cloudflare

- Requests over 100 MB are refused there, so uploads through the portal stop at 95 MB.
- Connections that are silent for about 100 seconds are cut. Long answers send a sign of life every
  20 seconds (`streaming.py`).
- The visitor's real address comes from a header. Only requests from our own proxy may set it.

## Names from version 1

Containers, images and volumes start with `lab-` or `lab/`, and tokens with `lab_`. That is what the
first version used, and changing it would cut off the apps that are already deployed.
