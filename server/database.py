"""SQLite schema. Runtime DB files stay outside Git."""
import os
from mmt_common import Database, ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS account (
    id INTEGER PRIMARY KEY CHECK(id=1), password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, csrf TEXT NOT NULL, expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
    daily_seconds INTEGER NOT NULL DEFAULT 7200,
    last_seen REAL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS pair_codes (
    code_hash TEXT PRIMARY KEY, name TEXT NOT NULL, expires REAL NOT NULL,
    enrollment_id TEXT, device_id TEXT REFERENCES devices(id)
);
CREATE TABLE IF NOT EXISTS usage (
    device_id TEXT REFERENCES devices(id), day TEXT, seconds INTEGER NOT NULL,
    PRIMARY KEY(device_id, day)
);
CREATE TABLE IF NOT EXISTS allowances (
    device_id TEXT REFERENCES devices(id), day TEXT, seconds INTEGER NOT NULL,
    PRIMARY KEY(device_id, day)
);
CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id),
    day TEXT NOT NULL, minutes INTEGER NOT NULL, reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', created REAL NOT NULL, decided REAL
);
CREATE INDEX IF NOT EXISTS requests_device ON requests(device_id, created);
"""


def create_database():
    database = Database(os.getenv("MMT_SERVER_DB", ROOT / "data/server.sqlite3"))
    database.initialize(SCHEMA)
    return database
