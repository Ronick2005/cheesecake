"""The server's own key: a file next to the database, never inside it.

Everything secret that the server must be able to make again comes from this key. A copy of the
database alone can therefore not be used to sign in.
"""

import hashlib
import hmac
import os
import secrets
import threading

from .config import settings

_lock = threading.Lock()
_loaded: dict[str, bytes] = {}


def _server_key() -> bytes:
    path = settings.data / "server.key"
    with _lock:
        if str(path) not in _loaded:
            settings.data.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(handle, "w") as f:
                    f.write(secrets.token_hex(32))
            key = bytes.fromhex(path.read_text().strip())
            if len(key) != 32:
                raise RuntimeError(f"{path} is damaged. Restore it from a backup.")
            _loaded[str(path)] = key
        return _loaded[str(path)]


def derive(purpose: str, *parts: str) -> bytes:
    """32 bytes that only this server can make. The purpose keeps uses apart."""
    message = "\0".join([purpose, *parts]).encode()
    return hmac.new(_server_key(), message, hashlib.sha256).digest()
