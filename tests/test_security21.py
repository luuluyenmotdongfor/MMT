"""Security invariants: actual crypto, strict events, migration and cache ingress."""

import hashlib
import json
import os
from pathlib import Path
from contextlib import closing
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from uuid import uuid4
from pydantic import ValidationError
from shared.crypto import encrypt, decrypt, b64, key_from_env, local_seal, local_open
from shared.policy import sign_policy, verify_policy, OFFLINE_SECONDS
from shared.events import Event, Delivery, domain_subject
from server.security import hash_password, verify_password
from server.security_routes import PairCode, Enrollment
from server.database import create_database, SCHEMA
from server.policies import read_text
from agent.core import Agent


class CryptoTests(unittest.TestCase):
    def test_scrypt_random_salts_and_password_verification(self):
        a, b = hash_password("long-password-21"), hash_password("long-password-21")
        self.assertNotEqual(a, b)
        self.assertTrue(a.startswith("scrypt$"))
        self.assertTrue(verify_password("long-password-21", a))
        self.assertFalse(verify_password("wrong-password", a))

    def test_new_short_password_rejected(self):
        with self.assertRaises(ValueError):
            hash_password("short")

    def test_legacy_pbkdf2_verifies_only_for_migration(self):
        salt = os.urandom(16)
        digest = hashlib.pbkdf2_hmac("sha256", b"legacy-pass", salt, 600000).hex()
        self.assertTrue(verify_password("legacy-pass", salt.hex() + ":" + digest))
        self.assertFalse(verify_password("different", salt.hex() + ":" + digest))
        self.assertFalse(verify_password("legacy-pass", "broken"))

    def test_aes_nonce_random_and_aad_binding(self):
        a, b = encrypt("private child", "row:A"), encrypt("private child", "row:A")
        self.assertNotEqual(a, b)
        self.assertNotIn("private child", a)
        self.assertEqual(decrypt(a, "row:A"), "private child")
        with self.assertRaises(ValueError):
            decrypt(a, "row:B")

    def test_aes_ciphertext_tampering_and_wrong_key_rejected(self):
        a = encrypt("secret", "row")
        import base64
        raw = bytearray(base64.urlsafe_b64decode(a[5:]))
        raw[-1] ^= 1  # Mutate an authenticated byte, not unused base64 padding bits.
        bad = "aes1:" + base64.urlsafe_b64encode(raw).decode()
        with self.assertRaises(ValueError):
            decrypt(bad, "row")
        with self.assertRaises(ValueError):
            decrypt(a, "row", os.urandom(32))

    def test_key_is_required_and_must_have_256_bits(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                key_from_env()
        with patch.dict(os.environ, {"OGK_MASTER_KEY": b64(b"too-short")}):
            with self.assertRaises(RuntimeError):
                key_from_env()

    def test_local_secret_roundtrip(self):
        encrypted = local_seal("opaque-token", "identity")
        self.assertNotIn("opaque-token", encrypted)
        self.assertEqual(local_open(encrypted, "identity"), "opaque-token")
        with self.assertRaises(ValueError):
            local_open(encrypted, "other")


class EventTests(unittest.TestCase):
    def data(self, **changes):
        return {
            "ts": datetime.now(timezone.utc),
            "device_id": "d",
            "child_id": "c",
            "type": "domain_query",
            "subject": "Library.School.Example.",
            "duration_sec": 0,
            "policy_id": "d:1",
            **changes,
        }

    def test_seven_fields_and_delivery_metadata_separate(self):
        self.assertEqual(
            set(Event.model_fields),
            {
                "ts",
                "device_id",
                "child_id",
                "type",
                "subject",
                "duration_sec",
                "policy_id",
            },
        )
        e = Event(**self.data())
        d = Delivery(idempotency_key=uuid4(), event=e)
        self.assertEqual(d.event.subject, "school.example")

    def test_domain_etld_plus_one_uses_offline_psl(self):
        self.assertEqual(domain_subject("www.hcmus.edu.vn"), "hcmus.edu.vn")
        self.assertEqual(domain_subject("a.school.example"), "school.example")
        self.assertEqual(domain_subject("one.project.github.io"), "project.github.io")

    def test_urls_paths_titles_and_extra_fields_rejected(self):
        for value in (
            "https://school.example/private?q=1",
            "school.example/private",
            "127.0.0.1",
            "edu.vn",
        ):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                Event(**self.data(subject=value))
        with self.assertRaises(ValidationError):
            Event(**self.data(window_title="private"))
        with self.assertRaises(ValidationError):
            Event(**self.data(type="app_start", subject=r"C:\Users\Child\app.exe"))
        with self.assertRaises(ValidationError):
            Event(**self.data(type="app_start", subject="Homework document"))

    def test_unknown_type_and_control_free_text_rejected(self):
        with self.assertRaises(ValidationError):
            Event(**self.data(type="clock_changed"))
        with self.assertRaises(ValidationError):
            Event(**self.data(type="locked", subject="reason text"))
        self.assertIsNone(Event(**self.data(type="locked", subject=None)).subject)

    def test_naive_time_bool_duration_and_domain_duration_rejected(self):
        for data in (
            self.data(ts=datetime.now()),
            self.data(duration_sec=True),
            self.data(duration_sec=-1),
            self.data(duration_sec=3),
        ):
            with self.assertRaises(ValidationError):
                Event(**data)

    def test_app_basename_normalization(self):
        self.assertEqual(
            Event(
                **self.data(type="app_stop", subject="NOTEPAD.EXE", duration_sec=42)
            ).subject,
            "notepad.exe",
        )

    def test_consent_is_explicit_strict_boolean(self):
        for bad in (False, 1, "true"):
            with self.assertRaises(ValidationError):
                PairCode(
                    name="PC",
                    child_id="c",
                    parent_acknowledged=bad,
                    notice_version="ogk-2.1",
                )
            with self.assertRaises(ValidationError):
                Enrollment(
                    code="12345678",
                    enrollment_id=uuid4(),
                    fingerprint="a" * 64,
                    child_acknowledged=bad,
                    notice_version="ogk-2.1",
                )


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.key = b64(os.urandom(32))
        self.now = time.time()
        self.policy = {
            "id": "d",
            "policy_id": "d:2",
            "policy_version": 2,
            "expires_at": self.now + OFFLINE_SECONDS,
            "daily_seconds": 120,
        }

    def test_signature_is_canonical_and_valid(self):
        a = sign_policy(self.policy, self.key)
        b = sign_policy(dict(reversed(list(self.policy.items()))), self.key)
        self.assertEqual(a["hmac"], b["hmac"])
        verify_policy(a, self.key, "d", 1, now=self.now)

    def test_tampered_wrong_device_and_wrong_key_rejected(self):
        p = sign_policy(self.policy, self.key)
        for value, key, did in (
            ({**p, "daily_seconds": 999}, self.key, "d"),
            (p, b64(os.urandom(32)), "d"),
            (p, self.key, "other"),
        ):
            with self.assertRaises(ValueError):
                verify_policy(value, key, did, now=self.now)

    def test_valid_old_version_or_expired_policy_rejected(self):
        p = sign_policy(self.policy, self.key)
        with self.assertRaises(ValueError):
            verify_policy(p, self.key, "d", 3, now=self.now)
        with self.assertRaises(ValueError):
            verify_policy(p, self.key, "d", now=self.now + OFFLINE_SECONDS)
        with self.assertRaises(ValueError):
            verify_policy(
                p, self.key, "d", now=self.now, minimum_expiry=p["expires_at"] + 1
            )

    def test_agent_rejects_bad_policy_without_overwriting_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            agent = Agent(Path(folder) / "a.db", "http://127.0.0.1:1")
            identity = {"device_id": "d", "policy_key": self.key}
            with agent.db.connect(write=True) as c:
                agent.accept_policy(c, sign_policy(self.policy, self.key), identity)
            with self.assertRaises(ValueError), agent.db.connect(write=True) as c:
                agent.accept_policy(
                    c,
                    sign_policy(
                        {**self.policy, "policy_version": 1, "policy_id": "d:1"},
                        self.key,
                    ),
                    identity,
                )
            with agent.db.connect() as c:
                self.assertEqual(agent.get(c, "policy")["policy_version"], 2)

    def test_72_hour_cache_expiry_opens_quota_app_and_dns(self):
        with tempfile.TemporaryDirectory() as folder:
            agent = Agent(Path(folder) / "a.db", "http://127.0.0.1:1")
            with agent.db.connect(write=True) as c:
                agent.put(
                    c,
                    "policy",
                    {
                        **self.policy,
                        "expires_at": self.now - 1,
                        "lock_on_limit": True,
                        "app_rules": [{}],
                        "web_policy": {"enabled": True},
                        "schedule_policy": {"enabled": True},
                    },
                )
            with agent.db.connect() as c:
                effective = agent.effective_policy(c)
            self.assertTrue(effective["offline_expired"])
            self.assertFalse(effective["lock_on_limit"])
            self.assertFalse(effective["app_rules"])
            self.assertFalse(effective["web_policy"])


class Migration21Tests(unittest.TestCase):
    def test_legacy_account_devices_data_and_privacy_migrate_idempotently(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "s.db"
            salt = os.urandom(16)
            password = (
                salt.hex()
                + ":"
                + hashlib.pbkdf2_hmac("sha256", b"legacy-pass", salt, 600000).hex()
            )
            with closing(sqlite3.connect(path)) as c, c:
                c.executescript(SCHEMA)
                c.execute("INSERT INTO account VALUES(1,?)", (password,))
                c.execute(
                    "INSERT INTO devices VALUES('d','Private child PC','old-token-hash',90,1,0)"
                )
                c.execute("INSERT INTO usage VALUES('d','2026-11-01',77)")
                c.execute(
                    "INSERT INTO applications VALUES('d','hash','app.exe','C:\\Users\\PrivateChild\\app.exe','',0)"
                )
                c.execute("INSERT INTO sessions VALUES('old','csrf',99999999999)")
            with patch.dict(os.environ, {"MMT_SERVER_DB": str(path)}):
                db = create_database()
                create_database()
            with db.connect() as c:
                user = c.execute("SELECT * FROM users").fetchone()
                device = c.execute("SELECT * FROM devices").fetchone()
                self.assertEqual(user["role"], "parent")
                self.assertNotEqual(user["id"], "1")
                self.assertEqual(device["owner_id"], user["id"])
                self.assertTrue(device["child_id"])
                self.assertTrue(device["needs_reenroll"])
                self.assertEqual(
                    c.execute("SELECT seconds FROM usage").fetchone()[0], 77
                )
                self.assertEqual(
                    c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0
                )
                self.assertEqual(
                    c.execute("SELECT exe_path FROM applications").fetchone()[0], ""
                )
                self.assertNotIn("Private child", device["name"])
                self.assertEqual(
                    read_text(device["name"], "devices:d:name"), "Private child PC"
                )
                self.assertEqual(
                    [r[1] for r in c.execute("PRAGMA table_info(events)")],
                    [
                        "ts",
                        "device_id",
                        "child_id",
                        "type",
                        "subject",
                        "duration_sec",
                        "policy_id",
                        "idempotency_key",
                    ],
                )
                self.assertEqual(
                    c.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0], 1
                )

    def test_startup_with_wrong_master_key_fails(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"MMT_SERVER_DB": str(Path(folder) / "s.db")}),
        ):
            create_database()
            with patch.dict(os.environ, {"OGK_MASTER_KEY": b64(os.urandom(32))}):
                with self.assertRaises(ValueError):
                    create_database()

    def test_agent_migration_keeps_usage_but_disables_legacy_bearer(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.db"
            agent = Agent(path, "http://127.0.0.1:1")
            with agent.db.connect(write=True) as c:
                c.execute("INSERT INTO usage VALUES('2026-11-01',77)")
                c.execute(
                    "INSERT INTO settings VALUES('identity',?)",
                    (json.dumps({"device_id": "d", "token": "legacy-secret"}),),
                )
            agent = Agent(path, "http://127.0.0.1:1")
            with agent.db.connect() as c:
                self.assertEqual(agent.get(c, "identity")["legacy_device_id"], "d")
                self.assertNotIn("token", agent.get(c, "identity"))
                self.assertNotIn(
                    "legacy-secret",
                    c.execute(
                        "SELECT value FROM settings WHERE key='identity'"
                    ).fetchone()[0],
                )
                self.assertEqual(
                    c.execute("SELECT seconds FROM usage").fetchone()[0], 77
                )
            self.assertFalse(agent.snapshot()["paired"])


class BoundaryTests(unittest.TestCase):
    def request(self, host="127.0.0.1", client="127.0.0.1", scheme="http"):
        from starlette.requests import Request

        return Request(
            {
                "type": "http",
                "method": "GET",
                "scheme": scheme,
                "path": "/",
                "query_string": b"",
                "headers": [(b"host", host.encode())],
                "server": (host, 8000),
                "client": (client, 12345),
            }
        )

    def test_cookie_secure_default_and_explicit_loopback_override_only(self):
        from server.access import secure_cookie

        with patch.dict(os.environ, {"OGK_DEV_INSECURE_COOKIE": "0"}):
            self.assertTrue(secure_cookie(self.request()))
        with patch.dict(os.environ, {"OGK_DEV_INSECURE_COOKIE": "1"}):
            self.assertFalse(secure_cookie(self.request()))
            self.assertTrue(secure_cookie(self.request(host="192.168.1.2")))
            self.assertTrue(secure_cookie(self.request(client="192.168.1.3")))
            self.assertTrue(secure_cookie(self.request(scheme="https")))

    def test_rate_limiter_window_expires(self):
        from server.security import RateLimit
        from fastapi import HTTPException

        limiter = RateLimit()
        with patch("server.security.time.monotonic", return_value=100):
            for _ in range(10):
                limiter.check("fixture")
            with self.assertRaises(HTTPException) as cm:
                limiter.check("fixture")
            self.assertEqual(cm.exception.status_code, 429)
        with patch("server.security.time.monotonic", return_value=161):
            limiter.check("fixture")

    def test_windows_envelope_uses_aes_and_dpapi_key_wrapper(self):
        # Mock only Windows key wrapping; authenticated AES-GCM remains real.
        def wrapper(value, protect=True):
            return b"wrapped:" + value if protect else value.removeprefix(b"wrapped:")

        with (
            patch("shared.crypto.sys.platform", "win32"),
            patch("shared.crypto.dpapi", side_effect=wrapper) as wrap,
        ):
            encoded = local_seal("private-token", "identity")
            self.assertTrue(encoded.startswith("dpapi2:"))
            self.assertEqual(local_open(encoded, "identity"), "private-token")
            with self.assertRaises(ValueError):
                local_open(encoded, "policy")
            self.assertEqual(len(wrap.call_args_list[0].args[0]), 32)

    def test_sql_rejects_orphan_device_and_cross_parent_child_view(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"MMT_SERVER_DB": str(Path(folder) / "s.db")}),
        ):
            db = create_database()
            with db.connect(write=True) as c:
                for uid in ("p", "q"):
                    c.execute(
                        "INSERT INTO users(id,username,role,password_hash,owner_id,created) VALUES(?,?,'parent','!fixture',?,0)",
                        (uid, uid, uid),
                    )
                c.execute("INSERT INTO children VALUES('c','p','fixture','7-11',0)")
                with self.assertRaises(sqlite3.IntegrityError):
                    c.execute(
                        "INSERT INTO devices(id,name,token_hash,created) VALUES('d','fixture','h',0)"
                    )
                with self.assertRaises(sqlite3.IntegrityError):
                    c.execute(
                        "INSERT INTO devices(id,name,token_hash,created,owner_id,child_id) VALUES('d','fixture','h',0,'q','c')"
                    )
                with self.assertRaises(sqlite3.IntegrityError):
                    c.execute(
                        "INSERT INTO users(id,username,role,password_hash,owner_id,child_id,created) VALUES('v','viewer','child-view','!fixture','q','c',0)"
                    )

    def test_sql_event_type_and_device_child_policy_binding(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"MMT_SERVER_DB": str(Path(folder) / "s.db")}),
        ):
            db = create_database()
            with db.connect(write=True) as c:
                c.execute(
                    "INSERT INTO users(id,username,role,password_hash,owner_id,created) VALUES('p','p','parent','!fixture','p',0)"
                )
                for cid in ("c", "s"):
                    c.execute(
                        "INSERT INTO children VALUES(?,'p','fixture','7-11',0)", (cid,)
                    )
                c.execute(
                    "INSERT INTO devices(id,name,token_hash,created,owner_id,child_id) VALUES('d','fixture','h',0,'p','c')"
                )
                c.execute("INSERT INTO policy_revisions VALUES('d:1','d',1,0)")
                base = ["2026-11-30T00:00:00Z", "d", "c", "locked", None, 0, "d:1", "k"]
                for index, value in ((2, "s"), (3, "arbitrary"), (5, -1)):
                    row = base.copy()
                    row[index] = value
                    with self.assertRaises(sqlite3.IntegrityError):
                        c.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)", row)
                c.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)", base)
                with self.assertRaises(sqlite3.IntegrityError):
                    c.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)", base)


class RevokedAgentTests(unittest.TestCase):
    def test_confirmed_revocation_stops_controls_and_refresh_retries(self):
        from agent.core import AgentError

        with tempfile.TemporaryDirectory() as folder:
            agent = Agent(Path(folder) / "a.db", "http://127.0.0.1:1")
            with agent.db.connect(write=True) as c:
                agent.put(
                    c,
                    "identity",
                    {
                        "device_id": "d",
                        "refresh_token": "fixture",
                        "access_expires_at": 0,
                    },
                )
                agent.put(
                    c,
                    "policy",
                    {"web_policy": {"enabled": True}, "lock_on_limit": True},
                )
            agent.active = True
            with patch.object(
                agent, "http", side_effect=AgentError("revoked", 401)
            ) as http:
                with self.assertRaises(AgentError):
                    agent.access_identity()
                with self.assertRaises(AgentError):
                    agent.access_identity()
                self.assertEqual(http.call_count, 1)
            self.assertFalse(agent.snapshot()["paired"])
            self.assertFalse(agent.active)
            self.assertFalse(agent.snapshot()["lock_on_limit"])
            self.assertEqual(agent.web_policy(), {})
