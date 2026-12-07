"""SQLite schema. Runtime DB files stay outside Git."""

import os
from contextlib import contextmanager
from sqlalchemy import URL, create_engine
from sqlalchemy.pool import NullPool
from shared.common import Database, ROOT


class ServerDatabase(Database):
    def __init__(self, path):
        super().__init__(path)
        self.engine = create_engine(
            URL.create("sqlite", database=str(self.path.resolve())),
            connect_args={"timeout": 10}, poolclass=NullPool,
        )

    @contextmanager
    def open_connection(self):
        # Keep the SQLite row/executescript API used by existing migrations.
        with self.engine.connect() as connection:
            yield connection.connection.driver_connection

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
CREATE TABLE IF NOT EXISTS commands (
    id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id),
    status TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL,
    updated REAL NOT NULL, detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS commands_device ON commands(device_id,created);
CREATE TABLE IF NOT EXISTS control_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT NOT NULL REFERENCES devices(id),
    action TEXT NOT NULL, detail TEXT NOT NULL, at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS applications (
    device_id TEXT NOT NULL REFERENCES devices(id), app_id TEXT NOT NULL,
    name TEXT NOT NULL, exe_path TEXT NOT NULL, protected_reason TEXT NOT NULL,
    last_seen REAL NOT NULL, PRIMARY KEY(device_id,app_id)
);
CREATE TABLE IF NOT EXISTS application_usage (
    device_id TEXT NOT NULL, app_id TEXT NOT NULL, day TEXT NOT NULL, seconds INTEGER NOT NULL,
    PRIMARY KEY(device_id,app_id,day), FOREIGN KEY(device_id,app_id) REFERENCES applications(device_id,app_id)
);
CREATE TABLE IF NOT EXISTS application_rules (
    device_id TEXT NOT NULL, app_id TEXT NOT NULL, policy TEXT NOT NULL,
    PRIMARY KEY(device_id,app_id), FOREIGN KEY(device_id,app_id) REFERENCES applications(device_id,app_id)
);
CREATE TABLE IF NOT EXISTS app_grants (
    device_id TEXT NOT NULL, app_id TEXT NOT NULL, day TEXT NOT NULL, until REAL NOT NULL,
    PRIMARY KEY(device_id,app_id,day),
    FOREIGN KEY(device_id,app_id) REFERENCES applications(device_id,app_id)
);
CREATE TABLE IF NOT EXISTS exception_actions (
    id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id),
    action TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT REFERENCES devices(id),
    action TEXT NOT NULL, detail TEXT NOT NULL, at REAL NOT NULL, legacy_id INTEGER UNIQUE
);
"""


def create_database():
    from shared.crypto import key_from_env

    key_from_env()
    database = ServerDatabase(os.getenv("MMT_SERVER_DB", ROOT / "data/server.sqlite3"))
    database.initialize(SCHEMA)
    # Additive migration: preserve the user's 0.2 account, pairing, quotas and usage.
    with database.connect(write=True) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(devices)")}
        additions = {
            "measurement_mode": "TEXT NOT NULL DEFAULT 'demo'",
            "activity_state": "TEXT NOT NULL DEFAULT 'unknown'",
            "idle_seconds": "INTEGER",
            "lock_on_limit": "INTEGER NOT NULL DEFAULT 0",
            "control_ready": "INTEGER NOT NULL DEFAULT 0",
            "control_status": "TEXT NOT NULL DEFAULT 'Agent chưa hỗ trợ điều khiển.'",
            "schedule_policy": "TEXT NOT NULL DEFAULT '{}'",
            "web_policy": "TEXT NOT NULL DEFAULT '{}'",
            "dns_status": "TEXT NOT NULL DEFAULT '{}'",
            "family_policy": "TEXT NOT NULL DEFAULT '{}'",
            "exception_policy": "TEXT NOT NULL DEFAULT '{}'",
            "transparency": "TEXT NOT NULL DEFAULT '{}'",
            "weekday_seconds": "INTEGER",
            "weekend_seconds": "INTEGER",
        }
        for name, definition in additions.items():
            if name not in columns:
                connection.execute(
                    f"ALTER TABLE devices ADD COLUMN {name} {definition}"
                )
        connection.execute('UPDATE devices SET weekday_seconds=COALESCE(weekday_seconds,daily_seconds), weekend_seconds=COALESCE(weekend_seconds,daily_seconds)')
        command_columns = {row[1] for row in connection.execute('PRAGMA table_info(commands)')}
        if 'action' not in command_columns:
            connection.execute("ALTER TABLE commands ADD COLUMN action TEXT NOT NULL DEFAULT 'lock'")
        columns = {row[1] for row in connection.execute("PRAGMA table_info(requests)")}
        for name, definition in {
            "kind": "TEXT NOT NULL DEFAULT 'time'",
            "app_id": "TEXT",
            "feedback": "TEXT",
        }.items():
            if name not in columns:
                connection.execute(
                    f"ALTER TABLE requests ADD COLUMN {name} {definition}"
                )
        connection.execute("""INSERT OR IGNORE INTO audit_events(device_id,action,detail,at,legacy_id)
            SELECT device_id,action,detail,at,id FROM control_audit""")
    from server.migration21 import migrate

    migrate(database)
    return database
