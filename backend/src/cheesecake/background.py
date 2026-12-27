"""Work that repeats for as long as the server runs."""

import logging
import threading
import time
from collections.abc import Callable

from .config import settings
from .services import audit, github, health, previews, sessions
from .services.deployments import queue_from_github
from .services.proxy import sync_proxy

log = logging.getLogger(__name__)


def _repeat(seconds: int, *jobs: Callable[[], None]) -> None:
    def loop() -> None:
        while True:
            for job in jobs:
                try:
                    job()
                except Exception:
                    log.exception("%s failed", job.__name__)
            time.sleep(seconds)

    threading.Thread(target=loop, daemon=True).start()


def _check_github() -> None:
    github.check_branches(queue_from_github)


def start() -> None:
    threading.Thread(target=sync_proxy, daemon=True).start()
    _repeat(60, health.take_samples, previews.close_expired)
    _repeat(3600, sessions.forget_old, audit.forget_old)
    _repeat(settings.github_poll_seconds, _check_github)
