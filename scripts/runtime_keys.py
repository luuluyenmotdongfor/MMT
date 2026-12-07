"""Development launcher key persistence. Production takes OGK_MASTER_KEY from env."""

from pathlib import Path
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.crypto import b64, dpapi


def load_key(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raw = path.read_bytes()
    else:
        raw = os.urandom(32)
        if sys.platform == "win32":
            raw = dpapi(raw)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
    key = dpapi(raw, protect=False) if sys.platform == "win32" else raw
    if len(key) != 32:
        raise ValueError("Invalid persisted launcher key")
    return b64(key)


def environment(directory):
    env = dict(os.environ)
    suffix = ".dpapi" if sys.platform == "win32" else ".key"
    if not env.get("OGK_MASTER_KEY"):
        env["OGK_MASTER_KEY"] = load_key(Path(directory) / ("server" + suffix))
    if sys.platform != "win32" and not env.get("OGK_AGENT_KEY"):
        env["OGK_AGENT_KEY"] = load_key(Path(directory) / ("agent" + suffix))
    return env
