"""Servers in use must come through an upgrade with their accounts and apps."""

import sqlite3
from pathlib import Path

import pytest

from cheesecake import database
from cheesecake.config import settings

FIRST_VERSION = """
CREATE TABLE users(name TEXT PRIMARY KEY, pw TEXT NOT NULL, admin INTEGER NOT NULL DEFAULT 0);
CREATE TABLE tokens(hash TEXT PRIMARY KEY, expires INTEGER NOT NULL,
  user TEXT NOT NULL REFERENCES users(name) ON DELETE CASCADE);
CREATE TABLE apps(name TEXT PRIMARY KEY, owner TEXT NOT NULL, host_port INTEGER UNIQUE NOT NULL,
  env TEXT NOT NULL DEFAULT '{}', current INTEGER);
CREATE TABLE deployments(id INTEGER PRIMARY KEY AUTOINCREMENT, app TEXT NOT NULL,
  user TEXT NOT NULL, created INTEGER NOT NULL, status TEXT NOT NULL, inner_port INTEGER);
INSERT INTO users VALUES('chef','salt:hash',1);
INSERT INTO apps VALUES('portfolio','chef',9001,'{"A":"1"}',3);
INSERT INTO deployments VALUES(3,'portfolio','chef',1,'ok',3000);
"""


@pytest.fixture(autouse=True)
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(settings, "data", tmp_path)
    return tmp_path


def schema() -> dict[str, list]:
    with database.database() as db:
        names = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        return {
            n["name"]: sorted(r["name"] for r in db.execute(f"PRAGMA table_info({n['name']})"))
            for n in names
        }


def test_upgrade_from_the_first_version(data: Path) -> None:
    old = sqlite3.connect(data / "labd.db")
    old.executescript(FIRST_VERSION)
    old.close()
    database.migrate()
    database.migrate()
    with database.database() as db:
        app = db.execute("SELECT * FROM apps").fetchone()
        assert (app["tenant"], app["env"], app["current"], app["public"]) == (
            "chef",
            '{"A":"1"}',
            3,
            1,
        )
        assert db.execute("SELECT role FROM members").fetchall() == [{"role": "owner"}]
    assert (data / "before-version-2.db").exists()
    with sqlite3.connect(data / "labd.db") as untouched:
        assert untouched.execute("SELECT count(*) FROM apps").fetchone() == (1,)
    upgraded = schema()
    (data / "cheesecake.db").unlink()
    database.migrate()
    assert schema() == upgraded, "an upgraded database matches a new one"


def test_a_failed_change_is_undone() -> None:
    database.migrate()
    with pytest.raises(sqlite3.IntegrityError), database.database() as db:
        db.execute("INSERT INTO users VALUES('a','x',0)")
        db.execute("INSERT INTO users VALUES('a','x',0)")
    with database.database() as db:
        assert database.value(db, "SELECT count(*) FROM users") == 0
