CREATE TABLE users(
  name TEXT PRIMARY KEY, pw TEXT NOT NULL, admin INTEGER NOT NULL DEFAULT 0);

CREATE TABLE tokens(
  hash TEXT PRIMARY KEY, expires INTEGER NOT NULL,
  user TEXT NOT NULL REFERENCES users(name) ON DELETE CASCADE);

CREATE TABLE tenants(
  slug TEXT PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL, created INTEGER NOT NULL);

CREATE TABLE members(
  tenant TEXT NOT NULL REFERENCES tenants(slug) ON DELETE CASCADE,
  user TEXT NOT NULL REFERENCES users(name) ON DELETE CASCADE,
  role TEXT NOT NULL, PRIMARY KEY(tenant, user));

CREATE TABLE invites(
  id INTEGER PRIMARY KEY AUTOINCREMENT, hash TEXT UNIQUE NOT NULL,
  tenant TEXT NOT NULL REFERENCES tenants(slug) ON DELETE CASCADE,
  role TEXT NOT NULL, created_by TEXT NOT NULL, expires INTEGER NOT NULL);

-- What people did, shown on the Activity page.
CREATE TABLE events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, tenant TEXT NOT NULL, app TEXT,
  user TEXT NOT NULL, at INTEGER NOT NULL, text TEXT NOT NULL);

CREATE TABLE apps(
  name TEXT PRIMARY KEY, owner TEXT NOT NULL, host_port INTEGER UNIQUE NOT NULL,
  env TEXT NOT NULL DEFAULT '{}', current INTEGER,
  tenant TEXT NOT NULL DEFAULT '', public INTEGER NOT NULL DEFAULT 1,
  dockerfile TEXT NOT NULL DEFAULT '',   -- typed into the dashboard, used instead of the project's
  built_with TEXT NOT NULL DEFAULT '');  -- the Dockerfile of the latest build

CREATE TABLE deployments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, app TEXT NOT NULL, user TEXT NOT NULL,
  created INTEGER NOT NULL, status TEXT NOT NULL, inner_port INTEGER,
  log TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT '', seconds INTEGER, size INTEGER,
  commit_sha TEXT NOT NULL DEFAULT '');
CREATE INDEX deployments_app ON deployments(app, id);

-- Fingerprints of every file in a version, so two versions can be compared.
CREATE TABLE manifests(dep INTEGER PRIMARY KEY, files BLOB NOT NULL);

CREATE TABLE previews(
  app TEXT PRIMARY KEY, dep INTEGER NOT NULL, host_port INTEGER NOT NULL,
  expires INTEGER NOT NULL, user TEXT NOT NULL, ready INTEGER NOT NULL DEFAULT 0);

-- One health check per app per minute.
CREATE TABLE samples(
  app TEXT NOT NULL, at INTEGER NOT NULL, up INTEGER NOT NULL, cpu REAL, mem INTEGER);
CREATE INDEX samples_app ON samples(app, at);

-- Apps connected to a GitHub branch. seen: the newest commit we already tried.
CREATE TABLE links(
  app TEXT PRIMARY KEY, repo TEXT NOT NULL, branch TEXT NOT NULL,
  root TEXT NOT NULL DEFAULT '', port INTEGER, private INTEGER NOT NULL DEFAULT 0,
  auto INTEGER NOT NULL DEFAULT 1, user TEXT NOT NULL, seen TEXT NOT NULL DEFAULT '',
  error TEXT NOT NULL DEFAULT '');

-- Read-only deploy keys for private repositories.
CREATE TABLE repo_keys(
  tenant TEXT NOT NULL REFERENCES tenants(slug) ON DELETE CASCADE, repo TEXT NOT NULL,
  private TEXT NOT NULL, public TEXT NOT NULL, PRIMARY KEY(tenant, repo));
