"""Long answers: deployment progress as JSON lines, and container logs as text.

Proxies such as Cloudflare drop connections that stay silent, so both send a sign of life now and
then to clients that ask for it with ?ping=1.
"""

import asyncio
import contextlib
import json
import logging
import threading
from collections.abc import AsyncIterator, Callable
from typing import Any

from fastapi.responses import StreamingResponse

from .errors import ApiError
from .services.containers import Emit

log = logging.getLogger(__name__)

QUIET_SECONDS = 20
Work = Callable[[Emit], dict[str, Any]]


def stream_work(work: Work, ping: bool, finished: Callable[[], None]) -> StreamingResponse:
    """Run work in a thread and send its progress. It carries on if the client goes away."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    def put(item: dict[str, Any] | None) -> None:
        with contextlib.suppress(RuntimeError):  # the server is shutting down
            loop.call_soon_threadsafe(queue.put_nowait, item)

    def run() -> None:
        try:
            put({"result": work(lambda line: put({"log": line}))})
        except ApiError as e:
            put({"error": str(e)})
        except Exception:
            log.exception("A deployment failed unexpectedly")
            put({"error": "Internal server error, see: journalctl -u cheesecake"})
        finally:
            finished()
            put(None)

    async def lines() -> AsyncIterator[bytes]:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), QUIET_SECONDS if ping else None)
            except asyncio.TimeoutError:
                item = {"ping": 1}
            if item is None:
                return
            yield json.dumps(item).encode() + b"\n"

    threading.Thread(target=run, daemon=True).start()
    return StreamingResponse(lines(), media_type="application/x-ndjson")


async def _command_output(command: list[str], ping: bool) -> AsyncIterator[bytes]:
    process = await asyncio.create_subprocess_exec(
        *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    assert process.stdout  # noqa: S101 - we asked for a pipe
    reading: asyncio.Task[bytes] | None = None
    try:
        while True:
            reading = reading or asyncio.create_task(process.stdout.read(65536))
            done, _ = await asyncio.wait({reading}, timeout=QUIET_SECONDS)
            if done:
                chunk = reading.result()
                reading = None
                if not chunk:
                    return
                yield chunk
            elif ping:
                yield b"\0"
    finally:  # also when the client hangs up
        if reading:
            reading.cancel()
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await process.wait()


def stream_command(command: list[str], ping: bool) -> StreamingResponse:
    return StreamingResponse(_command_output(command, ping), media_type="text/plain; charset=utf-8")
