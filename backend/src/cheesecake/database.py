"""SQLite access and schema migrations.

Migrations are numbered SQL files in migrations/. PRAGMA user_version holds the last one applied.
"""

import re
import shutil
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from typing import Any

from .config import settings

Connection = sqlite3.Connection
Row = dict[str, Any]


def _dict_row(cursor: sqlite3.Cursor, values: tuple[Any, ...]) -> Row:
    return {column[0]: value for column, value in zip(cursor.description, values, strict=True)}


@contextmanager
def database() -> Iterator[Connection]:
    """A connection whose changes are saved together, or not at all if something fails."""
    connection = sqlite3.connect(settings.data / "cheesecake.db", timeout=20)
    connection.row_factory = _dict_row
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def value(db: Connection, sql: str, *params: Any) -> Any:
    """The first column of the first row, or None."""
    row = db.execute(sql, params).fetchone()
    return next(iter(row.values())) if row else None


def migrate() -> None:
    """Bring the database up to date. Safe to run at every start."""
    settings.data.mkdir(parents=True, exist_ok=True)
    path, old = settings.data / "cheesecake.db", settings.data / "labd.db"
    if old.exists() and not path.exists():
        shutil.copy2(old, path)  # version 1 can still be started again
    with database() as db:
        version = value(db, "PRAGMA user_version")
        if version == 0 and value(db, "SELECT 1 FROM sqlite_master WHERE name='apps'"):
            shutil.copy2(path, settings.data / "before-version-2.db")
            _adopt_version_1(db)
            version = 1
    for file in sorted(resources.files(__package__).joinpath("migrations").iterdir(), key=str):
        number = int(file.name[:4]) if re.fullmatch(r"\d{4}_\w+\.sql", file.name) else 0
        if number > version:
            with database() as db:
                db.executescript(f"BEGIN;{file.read_text()}\nPRAGMA user_version={number};COMMIT;")


def _adopt_version_1(db: Connection) -> None:
    """Databases from before version 2 had no numbers. Add whatever theirs is missing."""
    sql = resources.files(__package__).joinpath("migrations/0001_initial.sql").read_text()
    wanted = sqlite3.connect(":memory:")
    wanted.executescript(sql)
    db.execute("BEGIN IMMEDIATE")
    had_tenants = _columns(db, "apps") >= {"tenant"}
    tables = wanted.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL")
    for kind, name, statement in tables.fetchall():
        if name.startswith("sqlite_"):
            continue
        if not value(db, "SELECT 1 FROM sqlite_master WHERE name=?", name):
            db.execute(statement)
        elif kind == "table":
            for _, column, kind_, required, default, _ in wanted.execute(
                f"PRAGMA table_info({name})"
            ).fetchall():
                if column not in _columns(db, name):
                    rule = f"{kind_} NOT NULL DEFAULT {default}" if required else kind_
                    db.execute(f"ALTER TABLE {name} ADD COLUMN {column} {rule}")
    wanted.close()
    if not had_tenants:  # the very first version: give every user a tenant with their apps
        now = int(time.time())
        for user in db.execute("SELECT name FROM users").fetchall():
            name = user["name"]
            db.execute("INSERT INTO tenants VALUES(?,?,'active',?)", (name, name, now))
            db.execute("INSERT INTO members VALUES(?,?,'owner')", (name, name))
            db.execute("UPDATE apps SET tenant=? WHERE owner=?", (name, name))
    db.execute("PRAGMA user_version=1")


def _columns(db: Connection, table: str) -> set[str]:
    return {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
