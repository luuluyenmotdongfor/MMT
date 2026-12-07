"""Shared SQLite helpers; lab calendar days use Vietnam time (UTC+7)."""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
VIETNAM = timezone(timedelta(hours=7))


def today() -> str:
    return datetime.now(VIETNAM).date().isoformat()


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def open_connection(self):
        return closing(sqlite3.connect(self.path, timeout=10))

    @contextmanager
    def connect(self, write=False):
        with self.open_connection() as connection, self.transaction(connection, write):
            yield connection

    @staticmethod
    @contextmanager
    def transaction(connection, write):
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA secure_delete=ON")
        try:
            if write:
                connection.execute("BEGIN IMMEDIATE")
            yield
            connection.commit()
        except Exception:
            connection.rollback()
            raise

    def initialize(self, schema):
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(schema)
