"""The ch command as one downloadable file, for machines without a package manager."""

import io
import zipfile
from importlib import resources

SHEBANG = b"#!/usr/bin/env python3\n"
MAIN = "from cheesecake_cli.main import main\n\nmain()\n"


def build_zipapp(server: str) -> bytes:
    """Python can run a zip file directly. The copy we hand out knows this server's address."""
    buffer = io.BytesIO(SHEBANG)
    buffer.seek(0, io.SEEK_END)
    package = resources.files("cheesecake_cli")
    with zipfile.ZipFile(buffer, "a", zipfile.ZIP_DEFLATED) as z:
        z.writestr("__main__.py", MAIN)
        for file in package.iterdir():
            if file.name.endswith(".py") and file.name != "default_server.py":
                z.writestr(f"cheesecake_cli/{file.name}", file.read_text())
        z.writestr("cheesecake_cli/default_server.py", f"DEFAULT_SERVER = {server!r}\n")
    return buffer.getvalue()


INSTALL_SCRIPT = """\
#!/bin/sh
set -e
command -v python3 >/dev/null || { echo "python3 is required"; exit 1; }
mkdir -p "$HOME/.local/bin"
curl -fsSL "%(base)s/cli" -o "$HOME/.local/bin/ch"
chmod +x "$HOME/.local/bin/ch"
echo "Installed: $HOME/.local/bin/ch"
echo "If your terminal cannot find ch, add $HOME/.local/bin to your PATH. Next: ch login"
"""
