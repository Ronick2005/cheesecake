-- Stronger sign-in. Only new tables, so the previous version still works if an update goes back.
-- The old "tokens" table is no longer read: everyone signs in again, with a second step.

CREATE TABLE sessions(
  id TEXT PRIMARY KEY, user TEXT NOT NULL REFERENCES users(name) ON DELETE CASCADE,
  kind TEXT NOT NULL,                    -- browser or terminal
  device TEXT NOT NULL, address TEXT NOT NULL, created INTEGER NOT NULL, used INTEGER NOT NULL,
  expires INTEGER NOT NULL,
  confirmed INTEGER NOT NULL,            -- when the person last typed a code
  hash TEXT UNIQUE,                      -- terminals: the hash of their token
  salt TEXT NOT NULL DEFAULT '',         -- browsers: their key is made from this and turn
  turn INTEGER NOT NULL DEFAULT 0, turned INTEGER NOT NULL DEFAULT 0);
CREATE INDEX sessions_user ON sessions(user);

-- The secret is made from key_id and the server's key file, so it is not in the database.
CREATE TABLE two_step(
  user TEXT PRIMARY KEY REFERENCES users(name) ON DELETE CASCADE,
  key_id TEXT NOT NULL, last INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL);
CREATE TABLE recovery_codes(
  user TEXT NOT NULL REFERENCES users(name) ON DELETE CASCADE, hash TEXT NOT NULL,
  PRIMARY KEY(user, hash));

-- Accounts at GitHub and Google that can sign in as a user.
CREATE TABLE identities(
  provider TEXT NOT NULL, subject TEXT NOT NULL,
  user TEXT NOT NULL REFERENCES users(name) ON DELETE CASCADE,
  name TEXT NOT NULL, created INTEGER NOT NULL,
  PRIMARY KEY(provider, subject), UNIQUE(user, provider));

-- For scripts: one tenant, limited rights, an end date.
CREATE TABLE api_tokens(
  id INTEGER PRIMARY KEY AUTOINCREMENT, hash TEXT UNIQUE NOT NULL,
  user TEXT NOT NULL REFERENCES users(name) ON DELETE CASCADE,
  tenant TEXT NOT NULL REFERENCES tenants(slug) ON DELETE CASCADE,
  name TEXT NOT NULL, rights TEXT NOT NULL,
  created INTEGER NOT NULL, expires INTEGER NOT NULL, used INTEGER);

-- Sign-ins and changes to accounts. Kept when a user is removed.
CREATE TABLE security_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, at INTEGER NOT NULL,
  serious INTEGER NOT NULL DEFAULT 0, text TEXT NOT NULL,
  address TEXT NOT NULL DEFAULT '', device TEXT NOT NULL DEFAULT '');
CREATE INDEX security_events_user ON security_events(user, id);
