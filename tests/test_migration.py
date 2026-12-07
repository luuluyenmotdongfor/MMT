"""Legacy 0.2 data must survive the additive server/agent migration."""
import os
from pathlib import Path
from contextlib import closing
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from agent.core import Agent, AgentError
from server.database import create_database


class MigrationTests(unittest.TestCase):
    def test_v05_request_rows_migrate_without_changing_kind_or_granting_again(self):
        with tempfile.TemporaryDirectory() as directory:
            server_path = Path(directory)/"server.sqlite3"
            with closing(sqlite3.connect(server_path)) as c, c:
                c.executescript("""
                CREATE TABLE devices(id TEXT PRIMARY KEY,name TEXT NOT NULL,token_hash TEXT NOT NULL UNIQUE,
                  daily_seconds INTEGER NOT NULL DEFAULT 7200,last_seen REAL,created REAL NOT NULL);
                CREATE TABLE requests(id TEXT PRIMARY KEY,device_id TEXT NOT NULL,day TEXT NOT NULL,
                  minutes INTEGER NOT NULL,reason TEXT NOT NULL,status TEXT NOT NULL,created REAL NOT NULL,decided REAL);
                INSERT INTO devices VALUES('old','Old device','hash',3600,10,1);
                INSERT INTO requests VALUES('r','old','2026-11-03',20,'Original request','approved',1,2);
                """)
            with patch.dict(os.environ, {"MMT_SERVER_DB": str(server_path)}):
                create_database(); database = create_database()
            with database.connect() as c:
                row = c.execute("SELECT * FROM requests WHERE id='r'").fetchone()
                self.assertEqual((row["kind"], row["app_id"], row["minutes"], row["status"]), ("time", None, 20, "approved"))
                self.assertEqual(c.execute("SELECT COUNT(*) FROM app_grants").fetchone()[0], 0)
            agent_path = Path(directory)/"agent.sqlite3"
            with closing(sqlite3.connect(agent_path)) as c, c:
                c.executescript("""
                CREATE TABLE outbox(id TEXT PRIMARY KEY,day TEXT NOT NULL,minutes INTEGER NOT NULL,
                  reason TEXT NOT NULL,status TEXT NOT NULL,created REAL NOT NULL);
                INSERT INTO outbox VALUES('r','2026-11-03',20,'Original request','approved',1);
                """)
            Agent(agent_path,"http://127.0.0.1:1")
            agent = Agent(agent_path,"http://127.0.0.1:1")
            row = agent.snapshot()["requests"][0]
            self.assertEqual((row["kind"],row["app_id"],row["status"],row["reason"]), ("time",None,"approved","Original request"))

    def test_server_upgrade_twice_preserves_demo_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"server.sqlite3"
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.executescript("""
                CREATE TABLE devices(id TEXT PRIMARY KEY,name TEXT NOT NULL,token_hash TEXT NOT NULL UNIQUE,
                  daily_seconds INTEGER NOT NULL DEFAULT 7200,last_seen REAL,created REAL NOT NULL);
                CREATE TABLE usage(device_id TEXT REFERENCES devices(id),day TEXT,seconds INTEGER NOT NULL,
                  PRIMARY KEY(device_id,day));
                INSERT INTO devices VALUES('old','Old demo','hash',3600,10,1);
                INSERT INTO usage VALUES('old','2026-11-03',123);
                """)
            with patch.dict(os.environ,{"MMT_SERVER_DB":str(path)}):
                create_database()
                database=create_database()
            with database.connect() as connection:
                row=connection.execute("SELECT * FROM devices WHERE id='old'").fetchone()
                self.assertEqual(row["measurement_mode"],"demo")
                self.assertEqual(row["daily_seconds"],3600)
                self.assertEqual(row["token_hash"],"hash")
                self.assertEqual(row["lock_on_limit"],0)
                self.assertEqual(row["control_ready"],0)
                self.assertEqual(row["schedule_policy"],"{}")
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM applications").fetchone()[0],0)
                self.assertEqual(connection.execute("SELECT seconds FROM usage").fetchone()[0],123)

    def test_windows_profile_from_v03_keeps_identity_and_no_automatic_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"server.sqlite3"
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.executescript("""
                CREATE TABLE devices(id TEXT PRIMARY KEY,name TEXT NOT NULL,token_hash TEXT NOT NULL UNIQUE,
                  daily_seconds INTEGER NOT NULL DEFAULT 7200,last_seen REAL,created REAL NOT NULL,
                  measurement_mode TEXT NOT NULL DEFAULT 'demo',activity_state TEXT NOT NULL DEFAULT 'unknown',idle_seconds INTEGER);
                INSERT INTO devices VALUES('win','Windows fixture','original-hash',60,10,1,'windows','active',5);
                """)
            with patch.dict(os.environ,{"MMT_SERVER_DB":str(path)}):
                create_database()
                database=create_database()
            with database.connect() as connection:
                row=connection.execute("SELECT * FROM devices WHERE id='win'").fetchone()
                self.assertEqual((row["measurement_mode"],row["token_hash"],row["daily_seconds"]),("windows","original-hash",60))
                self.assertEqual(row["lock_on_limit"],0)
                self.assertEqual(row["schedule_policy"],"{}")

    def test_legacy_agent_cannot_be_opened_as_windows_measurement(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"agent.sqlite3"
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.executescript("""
                CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE usage(day TEXT PRIMARY KEY,seconds INTEGER NOT NULL);
                INSERT INTO settings VALUES('identity','{"device_id":"legacy"}');
                INSERT INTO usage VALUES('2026-11-03',99);
                """)
            with self.assertRaises(AgentError):
                Agent(path,"http://127.0.0.1:1",mode="windows")
            old=Agent(path,"http://127.0.0.1:1",mode="demo")
            with old.db.connect() as connection:
                self.assertEqual(connection.execute("SELECT seconds FROM usage").fetchone()[0],99)


if __name__=="__main__":
    unittest.main()
