"""Deploying: get the code, build it, start it, and keep a record."""

import logging
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from ..config import settings
from ..database import Row, database, value
from ..errors import ApiError
from ..runtime import Progress, apps
from . import github, previews
from .apps import env_of
from .builds import PUBLIC_PREFIXES, fingerprint, make_readable, plan_build, unpack
from .containers import Emit, replace_container
from .docker import container, container_state, docker, image
from .proxy import sync_proxy
from .tenants import record

log = logging.getLogger(__name__)

KEEP_IMAGES = 5
KEEP_LOG = 200_000
_build_slot = threading.Semaphore(1)  # one build at a time, home servers are small
_STEP = re.compile(r"#\d+ \[(?:\S+ )?(\d+)/(\d+)\]")


def deploy(
    app: Row,
    user: str,
    *,
    archive: Path | None = None,
    link: Row | None = None,
    port: int | None = None,
    note: str = "",
    source: str = "",
    preview: bool = False,
    listener: Callable[[str], None] | None = None,
) -> int:
    """Deploy an upload or a connected branch. Returns the version, or raises ApiError.

    The caller holds the app's lock. Progress goes to the listener and to the dashboard.
    """
    name, started = app["name"], time.time()
    size = archive.stat().st_size if archive else None
    with database() as db:
        version = db.execute(
            "INSERT INTO deployments(app,user,created,status,note,source,size) "
            "VALUES(?,?,?,'building',?,?,?)",
            (name, user, int(started), note, source, size),
        ).lastrowid
    assert version is not None  # noqa: S101 - an INSERT always has a row id
    progress = apps.progress[name] = Progress(version, listener)

    def emit(line: str) -> None:
        progress.log.append(line)
        if step := _STEP.match(line):
            progress.fraction = max(progress.fraction, int(step[1]) / int(step[2]))
        if progress.listener:
            progress.listener(line)

    work = Path(tempfile.mkdtemp(dir=settings.data))
    status, kind, inner_port = "failed", "", None
    try:
        folder = work / "src"
        folder.mkdir()
        if link:
            folder = github.fetch(app, link, version, folder, emit)
        elif archive:
            folder = unpack(archive, folder)
        kind, inner_port = _build(app, version, folder, work, port, progress, emit)
        progress.stage = "start"
        emit("Starting...")
        if preview:
            previews.start(app, version, inner_port, user, emit)
        else:
            replace_container(name, version, inner_port, env_of(app), app["host_port"], emit)
            with database() as db:
                db.execute("UPDATE apps SET current=? WHERE name=?", (version, name))
        status = "ok"
        return version
    except ApiError as e:
        progress.log.append(f"Failed: {e}")
        raise
    finally:
        with database() as db:
            db.execute(
                "UPDATE deployments SET status=?, inner_port=?, log=?, kind=?, seconds=? "
                "WHERE id=?",
                (status, inner_port if status == "ok" else None,
                 "\n".join(progress.log)[-KEEP_LOG:], kind, round(time.time() - started), version),
            )  # fmt: skip
            outcome = "Deployed" if status == "ok" else "Failed to deploy"
            suffix = " as a preview" if preview and status == "ok" else ""
            record(db, app["tenant"], name, user, f"{outcome} version {version}{suffix}")
        apps.progress.pop(name, None)
        shutil.rmtree(work, ignore_errors=True)
        if status == "ok":
            _remove_old_images(name)
        else:
            docker("rmi", image(name, version))


def _build(
    app: Row, version: int, folder: Path, work: Path, port: int | None, progress: Progress,
    emit: Emit,
) -> tuple[str, int]:  # fmt: skip
    """Build the image. Returns what kind of project it was and the port it listens on."""
    make_readable(folder)
    visible = {k: v for k, v in env_of(app).items() if k.startswith(PUBLIC_PREFIXES)}
    plan = plan_build(folder, port, app["dockerfile"], sorted(visible))
    emit(f"Detected: {plan.kind}")
    dockerfile = folder / "Dockerfile"
    if plan.dockerfile:
        dockerfile = work / "Dockerfile"
        dockerfile.write_text(plan.dockerfile)
    with database() as db:
        db.execute("INSERT INTO manifests VALUES(?,?)", (version, fingerprint(folder)))
        text = dockerfile.read_text(errors="replace")[:50_000]
        db.execute("UPDATE apps SET built_with=? WHERE name=?", (text, app["name"]))

    progress.stage = "build"
    if not _build_slot.acquire(blocking=False):
        emit("Waiting for another build to finish...")
        _build_slot.acquire()
    try:
        arguments = [x for k, v in visible.items() for x in ("--build-arg", f"{k}={v}")]
        process = subprocess.Popen(
            ["docker", "build", "-t", image(app["name"], version), "-f", str(dockerfile),
             *arguments, str(folder)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
        )  # fmt: skip
        for line in process.stdout or ():
            emit(line.rstrip())
        if process.wait():
            raise ApiError("Build failed. The app that was running is untouched.")
    finally:
        _build_slot.release()
    return plan.kind, plan.port


def _remove_old_images(app: str) -> None:
    with database() as db:
        keep = {
            value(db, "SELECT current FROM apps WHERE name=?", app),
            value(db, "SELECT dep FROM previews WHERE app=?", app),
        }
        rows = db.execute(
            "SELECT id FROM deployments WHERE app=? AND status='ok' ORDER BY id DESC", (app,)
        ).fetchall()
        for row in rows[KEEP_IMAGES:]:
            if row["id"] not in keep:
                docker("rmi", image(app, row["id"]))
                db.execute("UPDATE deployments SET status='expired' WHERE id=?", (row["id"],))


def queue_from_github(app: str, user: str) -> None:
    """Deploy the newest commit of an app's branch in the background."""
    if apps.enqueue(app):
        threading.Thread(target=_deploy_from_github, args=(app, user), daemon=True).start()


def _deploy_from_github(name: str, user: str) -> None:
    try:
        with apps.lock(name):
            apps.dequeue(name)
            with database() as db:
                app = db.execute(
                    "SELECT a.* FROM apps a JOIN tenants t ON t.slug=a.tenant "
                    "WHERE a.name=? AND t.status='active'",
                    (name,),
                ).fetchone()
                link = db.execute("SELECT * FROM links WHERE app=?", (name,)).fetchone()
            if app and link:
                deploy(app, user, link=link, port=link["port"], source="push")
                if not app["current"]:
                    sync_proxy()
    except ApiError:
        pass  # kept in the deployment's output
    except Exception:
        log.exception("Deploying %s from GitHub failed", name)
    finally:
        apps.dequeue(name)


def recover() -> None:
    """Tidy up after a restart in the middle of a deployment."""
    for left in settings.data.glob("tmp*"):
        if left.is_dir():
            shutil.rmtree(left, ignore_errors=True)
        else:
            left.unlink(missing_ok=True)
    with database() as db:
        db.execute(  # look at those branches again
            "UPDATE links SET seen='' WHERE app IN "
            "(SELECT app FROM deployments WHERE status='building')"
        )
        db.execute("UPDATE deployments SET status='failed' WHERE status='building'")
        names = [row["name"] for row in db.execute("SELECT name FROM apps")]
        unfinished = [row["app"] for row in db.execute("SELECT app FROM previews WHERE ready=0")]
        db.execute("DELETE FROM previews WHERE ready=0")
    for name in unfinished:
        docker("rm", "-f", container(f"{name}-preview"))
    for name in names:
        previous = f"{container(name)}-prev"
        if container_state(container(name))[0] is None and container_state(previous)[0]:
            docker("rename", previous, container(name))
            docker("start", container(name))
