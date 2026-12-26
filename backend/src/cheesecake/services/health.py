"""Health checks: once a minute, is each app answering and what is it using?"""

import time
from concurrent.futures import ThreadPoolExecutor

from .. import schemas
from ..config import settings
from ..database import database, value
from ..runtime import apps
from ..security import DAY
from .containers import answers_http
from .docker import container, container_states, parse_size, usage

KEEP_DAYS = 7


def take_samples() -> None:
    now, states, using = int(time.time()), container_states(), usage()
    with database() as db:
        rows = db.execute("SELECT name, host_port FROM apps WHERE current IS NOT NULL").fetchall()
    # Apps someone stopped, or that are being changed right now, are not "down".
    watched = [
        (row["name"], row["host_port"])
        for row in rows
        if states.get(container(row["name"])) in ("running", "restarting")
        and not apps.is_busy(row["name"])
    ]
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda app: answers_http(app[1]), watched))
    with database() as db:
        for (name, _), up in zip(watched, answers, strict=True):
            cpu, memory = using.get(container(name), (None, None))
            db.execute("INSERT INTO samples VALUES(?,?,?,?,?)", (name, now, int(up), cpu, memory))
        db.execute("DELETE FROM samples WHERE at<?", (now - KEEP_DAYS * DAY,))


def history(app: str, week: bool) -> schemas.Health:
    """Averages in equal slots, oldest first. Slots without a check are empty."""
    span, count = (7 * DAY, 56) if week else (DAY, 48)
    width = span // count
    first = (int(time.time()) // width + 1) * width - span
    with database() as db:
        rows = db.execute(
            "SELECT (at-?)/? AS slot, avg(up) AS up, avg(cpu) AS cpu, avg(mem) AS mem "
            "FROM samples WHERE app=? AND at>=? GROUP BY slot",
            (first, width, app, first),
        ).fetchall()
        uptime = value(db, "SELECT avg(up) FROM samples WHERE app=? AND at>=?", app, first)
    measured = {row["slot"]: row for row in rows}
    empty = {"up": None, "cpu": None, "mem": None}
    slots = [
        schemas.HealthSlot.model_validate({**measured.get(n, empty), "at": first + n * width})
        for n in range(count)
    ]
    limit = parse_size(settings.app_memory)
    return schemas.Health(uptime=uptime, slots=slots, width=width, memory_limit=limit)
