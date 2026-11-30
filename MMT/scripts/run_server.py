"""Explicit loopback-only dev launcher. For production use TLS and env keys."""

from pathlib import Path
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.runtime_keys import environment

if __name__ == "__main__":
    os.environ.update(environment(Path(__file__).resolve().parents[1] / "data/secrets"))
    os.environ["OGK_DEV_INSECURE_COOKIE"] = "1"
    import uvicorn

    uvicorn.run("server.main:app", host="127.0.0.1", port=8000, access_log=False)
