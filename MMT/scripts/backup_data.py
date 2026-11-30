"""Back up local SQLite databases before an update. Copies remain under ignored data/."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def backup(data_directory):
    data = Path(data_directory)
    files = [data/name for name in ("server.sqlite3", "agent.sqlite3", "agent-windows.sqlite3") if (data/name).is_file()]
    if not files:
        return None
    target = data/"backups"/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target.mkdir(parents=True)
    for path in files:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=10)) as source:
            with closing(sqlite3.connect(target/path.name)) as destination:
                source.backup(destination)
    return target


if __name__ == "__main__":
    print("Database backup:", backup(ROOT/"data") or "No existing database to copy.")
