"""The security log: sign-ins and changes to accounts, with where they came from."""

import re
import time
from dataclasses import dataclass

from ..database import Connection, Row, database
from ..security import DAY

KEEP_DAYS = 180


@dataclass(frozen=True)
class Visit:
    """Where a request comes from."""

    address: str
    device: str
    via_portal: bool = False


BROWSERS = [("Edg", "Edge"), ("OPR", "Opera"), ("Firefox", "Firefox"), ("Chrome", "Chrome"),
            ("CriOS", "Chrome"), ("FxiOS", "Firefox"), ("Safari", "Safari")]  # fmt: skip
SYSTEMS = [("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Mac OS", "Mac"),
           ("Windows", "Windows"), ("CrOS", "ChromeOS"), ("Linux", "Linux")]  # fmt: skip


def device_name(user_agent: str) -> str:
    """ "Chrome on Mac". Only for people to recognize; anyone can send any User-Agent."""
    browser = next((name for mark, name in BROWSERS if f"{mark}/" in user_agent), "")
    system = next((name for mark, name in SYSTEMS if mark in user_agent), "")
    if user_agent.startswith("cheesecake-ch/"):
        return "ch"
    return " on ".join(filter(None, [browser, system])) or "Unknown device"


def clean(text: str, most: int = 60) -> str:
    return re.sub(r"[^\w .\-]", "", text).strip()[:most]


def record(db: Connection, user: str, visit: Visit, text: str, serious: bool = False) -> None:
    db.execute(
        "INSERT INTO security_events(user,at,serious,text,address,device) VALUES(?,?,?,?,?,?)",
        (user, int(time.time()), serious, text, visit.address, visit.device),
    )


def events(user: str | None = None, most: int = 50) -> list[Row]:
    """The newest events, of one user or of everyone."""
    with database() as db:
        rows: list[Row] = db.execute(
            "SELECT user, at, serious, text, address, device FROM security_events "
            "WHERE ? IS NULL OR user=? ORDER BY id DESC LIMIT ?",
            (user, user, most),
        ).fetchall()
    return rows


def forget_old() -> None:
    with database() as db:
        db.execute("DELETE FROM security_events WHERE at<?", (time.time() - KEEP_DAYS * DAY,))
