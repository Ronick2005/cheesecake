# Signing in

Everyone signs in with two steps: a password, GitHub or Google first, then a code from an
authenticator app. The first sign-in shows a QR code for the app, and ten recovery codes to keep.

## GitHub and Google

These need the public address (`--portal`). Each one is optional.

**GitHub.** Open GitHub, **Settings**, **Developer settings**, **OAuth Apps**, **New OAuth App**.

- Homepage URL: `https://portal.your.domain`
- Authorization callback URL: `https://portal.your.domain/api/oauth/github/callback`

Then make a client secret.

**Google.** Open [console.cloud.google.com](https://console.cloud.google.com), create a project, and
fill in the consent screen for external users. Then create a client ID for a web application.

- Authorized redirect URI: `https://portal.your.domain/api/oauth/google/callback`

Publish the app on the consent screen, or only the test users you list there can sign in.

**On the server,** add the ones you made to `/etc/cheesecake.env`, then restart:

```
CHEESECAKE_GITHUB_CLIENT_ID=...
CHEESECAKE_GITHUB_CLIENT_SECRET=...
CHEESECAKE_GOOGLE_CLIENT_ID=...
CHEESECAKE_GOOGLE_CLIENT_SECRET=...
```

```bash
sudo nano /etc/cheesecake.env
sudo systemctl restart cheesecake
```

People with an account connect GitHub or Google on their **Account** page. An equal name or email
address never connects anything by itself. Cheesecake only asks who the person is, and does not get
access to repositories or mail.

## Lost phone

1. Use a recovery code instead of the code from the app.
2. No codes either? A server admin chooses **Server**, **Users**, **Reset Two-Step**.
3. You are the only admin? On the server, run `sudo cheesecake reset-two-step NAME`.

Every code is refused? Codes depend on the time. Check the server's clock with `timedatectl`, and turn
on automatic time on the phone.

## Scripts and CI

Make a token on the **Account** page, or with `ch token NAME --rights deploy --days 90`. It works in
one tenant, until its end date, and never for accounts, members or the server.

| Rights | May |
|---|---|
| read | see apps, versions, logs and the names of settings |
| deploy | also deploy, preview, go back, start and stop |
| manage | also change settings, see their values, and delete apps |

## How it works

| | Lasts | Where it is | What the server stores |
|---|---|---|---|
| Access key, a JWT | 10 minutes | the page's memory | nothing |
| Renewal key | until it is used, at most 30 days | a cookie that scripts cannot read | a counter and a salt |
| `ch` login | 30 days | `~/.ch/config.json`, for you only | a hash |
| API token | up to a year | where you put it | a hash |

- Every request also checks that the session still exists, so ending one works at once. Roles always
  come from the database, never from the JWT.
- A renewal key works once. If an old one comes back, it was copied: the session ends for everyone,
  and the security log says so.
- On the home network the renewal key is in the browser's localStorage instead of a cookie, because
  all apps there share the server's host name. That connection is also not encrypted. Prefer the
  public address.
- Adding a token, approving a terminal, changing a password, and managing users need a code from the
  last ten minutes.
- Five wrong passwords in five minutes, or ten wrong codes in an hour, stop further attempts.
- Secrets of authenticator apps, recovery codes and renewal keys all depend on
  `/var/lib/cheesecake/server.key`. A copy of the database alone is no use to a thief. **Back up both
  files together.** Without the key, everyone has to be reset with `reset-two-step`.

Settings of apps and GitHub deploy keys are in the database as they are, because apps need them. Keep
backups somewhere safe.
