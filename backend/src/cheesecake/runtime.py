"""What the running server keeps in memory. This is why it runs as a single process."""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from .errors import Conflict

# Protects "check, then change" steps on the database that span several statements.
state_lock = threading.Lock()


@dataclass
class Progress:
    """A deployment that is running right now."""

    id: int
    listener: Callable[[str], None] | None = None
    stage: str = "unpack"
    fraction: float = 0.0
    log: list[str] = field(default_factory=list)


class AppRegistry:
    """Which apps are being changed, are waiting for a deployment, or are deploying."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}
        self._queued: set[str] = set()
        self.progress: dict[str, Progress] = {}

    def lock(self, app: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(app, threading.Lock())

    def is_busy(self, app: str) -> bool:
        return self.lock(app).locked()

    @contextmanager
    def exclusive(self, app: str) -> Iterator[None]:
        """Hold an app while changing it. Refuses instead of waiting if someone else has it."""
        lock = self.lock(app)
        if not lock.acquire(blocking=False):
            raise Conflict(f"'{app}' is already being changed. Try again shortly.")
        try:
            yield
        finally:
            lock.release()

    def enqueue(self, app: str) -> bool:
        """Returns False if the app was waiting already."""
        with self._guard:
            if app in self._queued:
                return False
            self._queued.add(app)
            return True

    def dequeue(self, app: str) -> None:
        with self._guard:
            self._queued.discard(app)

    def is_queued(self, app: str) -> bool:
        return app in self._queued


apps = AppRegistry()
