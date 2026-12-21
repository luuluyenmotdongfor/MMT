"""Transactional 0.6 -> 2.1 migration. No telemetry or secret is sent elsewhere."""

import json
import os
import time
from uuid import uuid4
from shared.crypto import encrypt, decrypt, seal_json, b64, key_from_env

SCHEMA = """
CREATE TABLE IF NOT EXISTS system_secrets(name TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS schema_migrations(version TEXT PRIMARY KEY, applied REAL NOT NULL);
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
 role TEXT NOT NULL CHECK(role IN ('parent','child-view','admin')),
 password_hash TEXT NOT NULL, owner_id TEXT REFERENCES users(id), child_id TEXT REFERENCES children(id),
 enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
 failed_attempts INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0,
 created REAL NOT NULL,
 CHECK((role='parent' AND owner_id=id AND child_id IS NULL) OR
       (role='admin' AND owner_id IS NULL AND child_id IS NULL) OR
       (role='child-view' AND owner_id IS NOT NULL AND child_id IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS children (
 id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id),
 display_name TEXT NOT NULL, age_band TEXT NOT NULL, created REAL NOT NULL,
 UNIQUE(id,owner_id)
);
CREATE TABLE IF NOT EXISTS device_tokens (
 token_hash TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id),
 kind TEXT NOT NULL CHECK(kind IN ('access','refresh')), family_id TEXT NOT NULL,
 expires REAL NOT NULL, revoked_at REAL, rotated_to TEXT, created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS tokens_device ON device_tokens(device_id,kind);
CREATE TABLE IF NOT EXISTS revocations (
 id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id), family_id TEXT,
 timestamp REAL NOT NULL, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS consent_receipts (
 id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id), child_id TEXT NOT NULL REFERENCES children(id),
 device_id TEXT NOT NULL REFERENCES devices(id), scope TEXT NOT NULL,
 parent_at REAL NOT NULL, child_at REAL NOT NULL, legal_basis TEXT NOT NULL,
 fingerprint_hash TEXT NOT NULL, notice_version TEXT NOT NULL, withdrawn_at REAL
);
CREATE TABLE IF NOT EXISTS policy_revisions (
 policy_id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id),
 version INTEGER NOT NULL, changed_at REAL NOT NULL, UNIQUE(device_id,version)
);
CREATE TABLE IF NOT EXISTS events (
 ts TEXT NOT NULL, device_id TEXT NOT NULL REFERENCES devices(id),
 child_id TEXT NOT NULL REFERENCES children(id),
 type TEXT NOT NULL CHECK(type IN ('app_start','app_stop','domain_query','blocked_app','blocked_domain','quota_warning','locked','unlock_request','override_granted')),
 subject TEXT, duration_sec INTEGER NOT NULL CHECK(typeof(duration_sec)='integer' AND duration_sec BETWEEN 0 AND 86400),
 policy_id TEXT NOT NULL REFERENCES policy_revisions(policy_id),
 idempotency_key TEXT NOT NULL, UNIQUE(device_id,idempotency_key)
);
CREATE INDEX IF NOT EXISTS event_child_time ON events(child_id,ts);
CREATE TABLE IF NOT EXISTS audit_logs (
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id TEXT REFERENCES users(id),
 device_id TEXT REFERENCES devices(id), child_id TEXT REFERENCES children(id),
 actor TEXT NOT NULL, role TEXT NOT NULL, timestamp REAL NOT NULL, ip_address TEXT NOT NULL,
 action TEXT NOT NULL, old_value TEXT NOT NULL, new_value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS erase_jobs (
 device_id TEXT PRIMARY KEY REFERENCES devices(id), generation INTEGER NOT NULL,
 created REAL NOT NULL, ack_at REAL
);
CREATE TABLE IF NOT EXISTS erased_children (
 child_id TEXT PRIMARY KEY REFERENCES children(id), erased_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS clock_alert_receipts (
 device_id TEXT NOT NULL REFERENCES devices(id), id TEXT NOT NULL,
 ts REAL NOT NULL, received REAL NOT NULL, PRIMARY KEY(device_id,id)
);
"""


def add_columns(c, table, additions):
    present = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
    for name, sql in additions.items():
        if name not in present:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {sql}")


def migrate(database):
    key_from_env()  # Fail before altering a DB if the server has no encryption key.
    database.initialize(SCHEMA)
    with database.connect(write=True) as c:
        sentinel = c.execute(
            "SELECT value FROM system_secrets WHERE name='key-check'"
        ).fetchone()
        if sentinel:
            if decrypt(sentinel[0], "server-key-check") != "ogk-master-key":
                raise ValueError("Wrong master key")
        else:
            c.execute(
                "INSERT INTO system_secrets VALUES('key-check',?)",
                (encrypt("ogk-master-key", "server-key-check"),),
            )
        add_columns(
            c,
            "devices",
            {
                "owner_id": "TEXT REFERENCES users(id)",
                "child_id": "TEXT REFERENCES children(id)",
                "policy_version": "INTEGER NOT NULL DEFAULT 1",
                "policy_key": "TEXT",
                "revoked_at": "REAL",
                "fingerprint_hash": "TEXT",
                "needs_reenroll": "INTEGER NOT NULL DEFAULT 1",
            },
        )
        add_columns(c, "sessions", {"user_id": "TEXT REFERENCES users(id)"})
        add_columns(
            c,
            "pair_codes",
            {
                "owner_id": "TEXT REFERENCES users(id)",
                "child_id": "TEXT REFERENCES children(id)",
                "target_device_id": "TEXT REFERENCES devices(id)",
                "parent_consent_at": "REAL",
                "notice_version": "TEXT",
                "response_cipher": "TEXT",
                "payload_hash": "TEXT",
            },
        )
        if c.execute("SELECT 1 FROM schema_migrations WHERE version='2.1'").fetchone():
            # Detect the wrong master key at startup, not after accepting writes.
            row = c.execute(
                "SELECT policy_key,id FROM devices WHERE policy_key IS NOT NULL LIMIT 1"
            ).fetchone()
            if row:
                decrypt(row[0], "devices:" + row[1] + ":policy_key")
            return
        legacy = c.execute("SELECT password_hash FROM account LIMIT 1").fetchone()
        has_devices = c.execute("SELECT 1 FROM devices LIMIT 1").fetchone()
        if legacy or has_devices:
            owner = str(uuid4())
            c.execute(
                "INSERT INTO users(id,username,role,password_hash,owner_id,enabled,created) VALUES(?,?,'parent',?,?,?,?)",
                (
                    owner,
                    "parent",
                    legacy[0] if legacy else "!disabled",
                    owner,
                    int(bool(legacy)),
                    time.time(),
                ),
            )
            for row in c.execute(
                "SELECT id,name,family_policy FROM devices"
            ).fetchall():
                child = str(uuid4())
                c.execute(
                    "INSERT INTO children VALUES(?,?,?,?,?)",
                    (
                        child,
                        owner,
                        encrypt(
                            json.loads(row["family_policy"]).get("child_name")
                            or row["name"],
                            "children:" + child + ":name",
                        ),
                        "unknown",
                        time.time(),
                    ),
                )
                c.execute(
                    "UPDATE devices SET owner_id=?,child_id=?,needs_reenroll=1 WHERE id=?",
                    (owner, child, row["id"]),
                )
        # Pre-2.1 browser sessions and legacy bearer hashes cannot authorize v2.1 APIs.
        c.execute("DELETE FROM sessions")
        c.execute("DELETE FROM pair_codes")
        for row in c.execute("SELECT * FROM devices").fetchall():
            c.execute(
                "UPDATE devices SET name=?,family_policy=?,policy_key=? WHERE id=?",
                (
                    encrypt(row["name"], "devices:" + row["id"] + ":name"),
                    encrypt(row["family_policy"], "devices:" + row["id"] + ":family"),
                    encrypt(
                        b64(os.urandom(32)), "devices:" + row["id"] + ":policy_key"
                    ),
                    row["id"],
                ),
            )
            c.execute(
                "INSERT OR IGNORE INTO policy_revisions VALUES(?,?,?,?)",
                (row["id"] + ":1", row["id"], 1, time.time()),
            )
        for row in c.execute("SELECT id,reason FROM requests").fetchall():
            c.execute(
                "UPDATE requests SET reason=? WHERE id=?",
                (
                    encrypt(row["reason"], "requests:" + row["id"] + ":reason"),
                    row["id"],
                ),
            )
        # Executable paths are transient controller data, never a server report field.
        c.execute("UPDATE applications SET exe_path=''")
        for row in c.execute("SELECT * FROM audit_events").fetchall():
            dev = c.execute(
                "SELECT owner_id,child_id FROM devices WHERE id=?", (row["device_id"],)
            ).fetchone()
            idx = c.execute(
                "INSERT INTO audit_logs(owner_id,device_id,child_id,actor,role,timestamp,ip_address,action,old_value,new_value) VALUES(?,?,?,'legacy-unknown','system',?,'unknown',?,'','')",
                (
                    dev["owner_id"] if dev else None,
                    row["device_id"],
                    dev["child_id"] if dev else None,
                    row["at"],
                    row["action"],
                ),
            ).lastrowid
            c.execute(
                "UPDATE audit_logs SET old_value=?,new_value=?,ip_address=? WHERE id=?",
                (
                    seal_json(None, f"audit:{idx}:old"),
                    seal_json(
                        {
                            "legacy_detail": row["detail"],
                            "provenance": "0.6: actor/IP/old value not recorded",
                        },
                        f"audit:{idx}:new",
                    ),
                    encrypt("unknown", f"audit:{idx}:ip"),
                    idx,
                ),
            )
        c.execute("DELETE FROM audit_events")
        c.execute("DELETE FROM control_audit")
        c.execute(
            "DELETE FROM account"
        )  # Kept as empty compatibility schema, never queried for auth.
        c.execute("INSERT INTO schema_migrations VALUES('2.1',?)", (time.time(),))
        c.execute(
            "CREATE INDEX IF NOT EXISTS devices_owner ON devices(owner_id,child_id)"
        )
        # Ownership is also enforced for writes outside the API.
        for operation in ("INSERT", "UPDATE"):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS device_owner_{operation.lower()} BEFORE {operation} ON devices
                WHEN NEW.child_id IS NULL OR NEW.owner_id IS NULL OR NOT EXISTS(
                  SELECT 1 FROM children WHERE id=NEW.child_id AND owner_id=NEW.owner_id)
                BEGIN SELECT RAISE(ABORT,'device child owner mismatch'); END""")

        for operation in ("INSERT", "UPDATE"):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS child_parent_{operation.lower()} BEFORE {operation} ON children
                WHEN NOT EXISTS(SELECT 1 FROM users WHERE id=NEW.owner_id AND role='parent')
                BEGIN SELECT RAISE(ABORT,'child requires parent owner'); END""")
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS viewer_child_{operation.lower()} BEFORE {operation} ON users
                WHEN NEW.role='child-view' AND NOT EXISTS(
                  SELECT 1 FROM children WHERE id=NEW.child_id AND owner_id=NEW.owner_id)
                BEGIN SELECT RAISE(ABORT,'viewer child owner mismatch'); END""")
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS event_binding_{operation.lower()} BEFORE {operation} ON events
                WHEN NOT EXISTS(SELECT 1 FROM devices d JOIN policy_revisions p ON p.device_id=d.id
                  WHERE d.id=NEW.device_id AND d.child_id=NEW.child_id AND p.policy_id=NEW.policy_id)
                BEGIN SELECT RAISE(ABORT,'event device child policy mismatch'); END""")

    # Compact after the first migration so removed plaintext is not left on
    # SQLite freelist/WAL pages. Old external backups require separate handling.
    with database.connect() as c:
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.execute("VACUUM")
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
