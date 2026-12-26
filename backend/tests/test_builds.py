import io
import os
import zipfile
from pathlib import Path

import pytest

from cheesecake.errors import ApiError
from cheesecake.services.builds import (
    fingerprint,
    make_readable,
    plan_build,
    read_fingerprint,
    unpack,
)


def write(folder: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    return folder


@pytest.mark.parametrize(
    ("files", "kind", "port"),
    [
        ({"index.html": ""}, "static site", 80),
        (
            {"Dockerfile": "FROM x\nEXPOSE 1\nexpose 5000/tcp", "package.json": "{}"},
            "Dockerfile",
            5000,
        ),
        ({"package.json": '{"scripts":{"start":"x"}}'}, "Node.js app", 3000),
        ({"package.json": '{"scripts":{"build":"x"}}'}, "static site built with npm", 80),
        ({"requirements.txt": "", "app.py": ""}, "Python app", 8000),
        ({"requirements.txt": "", "Procfile": "web: uvicorn a:b"}, "Python app", 8000),
    ],
)
def test_kinds_of_project(tmp_path: Path, files: dict[str, str], kind: str, port: int) -> None:
    plan = plan_build(write(tmp_path, files))
    assert (plan.kind, plan.port) == (kind, port)


@pytest.mark.parametrize(
    "files",
    [
        {},
        {"Dockerfile": "FROM x"},
        {"package.json": "{"},
        {"package.json": "[]"},
        {"package.json": "{}"},
        {"requirements.txt": ""},
        {"pyproject.toml": ""},
    ],
)
def test_projects_it_cannot_build(tmp_path: Path, files: dict[str, str]) -> None:
    with pytest.raises(ApiError):
        plan_build(write(tmp_path, files))


def test_a_typed_dockerfile_wins(tmp_path: Path) -> None:
    write(tmp_path, {"Dockerfile": "FROM x\nEXPOSE 1"})
    plan = plan_build(tmp_path, custom="FROM y\nEXPOSE 2\n")
    assert (plan.dockerfile, plan.port) == ("FROM y\nEXPOSE 2\n", 2)


def test_builds_see_browser_settings_before_the_code_is_copied(tmp_path: Path) -> None:
    write(tmp_path, {"package.json": '{"scripts":{"build":"x"}}', "package-lock.json": "{}"})
    text = plan_build(tmp_path, visible=["VITE_API"]).dockerfile or ""
    assert "npm ci" in text
    assert text.index("ARG VITE_API") < text.index("COPY . .")


def make_zip(path: Path, names: list[str]) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        for name in names:
            z.writestr(name, "x")
    return path


def test_zip_with_a_single_folder(tmp_path: Path) -> None:
    names = ["site/index.html", "site/.env", "site/node_modules/a.js", "__MACOSX/x"]
    folder = unpack(make_zip(tmp_path / "a.zip", names), tmp_path / "out")
    assert [p.name for p in folder.iterdir()] == ["index.html"]


def test_nothing_is_written_outside_the_folder(tmp_path: Path) -> None:
    (tmp_path / "out").mkdir()
    unpack(make_zip(tmp_path / "a.zip", ["../evil.txt", "index.html"]), tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()

    import tarfile

    with tarfile.open(tmp_path / "b.tar", "w") as tar:
        info = tarfile.TarInfo("../evil.txt")
        tar.addfile(info, io.BytesIO())
    with pytest.raises(ApiError):
        unpack(tmp_path / "b.tar", tmp_path / "out")


def test_not_an_archive(tmp_path: Path) -> None:
    (tmp_path / "x").write_text("hello")
    with pytest.raises(ApiError):
        unpack(tmp_path / "x", tmp_path / "out")


def test_other_users_can_read_the_project(tmp_path: Path) -> None:
    """The server's private umask once left /app/data unreadable for the user "node"."""
    old = os.umask(0o077)
    try:
        write(tmp_path / "src", {"data/projects.json": "[]", "run.sh": ""})
        (tmp_path / "src" / "run.sh").chmod(0o700)
    finally:
        os.umask(old)
    make_readable(tmp_path / "src")
    modes = {p.name: p.stat().st_mode & 0o777 for p in (tmp_path / "src").rglob("*")}
    assert modes == {"data": 0o755, "projects.json": 0o644, "run.sh": 0o755}


def test_fingerprints(tmp_path: Path) -> None:
    files = read_fingerprint(fingerprint(write(tmp_path, {"a/b.txt": "hi"})))
    assert files == {"a/b.txt": ["c22b5f917834", 2]}
