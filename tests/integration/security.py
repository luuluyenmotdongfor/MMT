"""Real HTTPS/WSS security regression. No real child data or native OS actions."""

import asyncio
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import sys
import tempfile
import time
from urllib.request import HTTPSHandler, HTTPCookieProcessor, ProxyHandler, build_opener
from http.cookiejar import CookieJar
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests.integration.pairing import Client
from tests.integration.secure_network import SecureLab
from server.security_routes import create_user, UserCreate
from server.security import verify_password
from shared.crypto import open_json
from shared.policy import verify_policy
from shared.common import Database, digest, today
from agent.core import Agent
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

PASSWORD = "security-fixture-21"


def client(lab, username=None, password=PASSWORD):
    c = Client(lab.parent.url)
    c.opener = build_opener(
        ProxyHandler({}),
        HTTPSHandler(context=lab.context),
        HTTPCookieProcessor(CookieJar()),
    )
    if username:
        c.csrf = c.call(
            "/api/login", "POST", {"username": username, "password": password}
        )["csrf"]
    return c


def enrollment(p, code, **changes):
    return {
        "code": code,
        "enrollment_id": str(uuid4()),
        "fingerprint": secrets.token_hex(32),
        "child_acknowledged": True,
        "notice_version": "ogk-2.1",
        "measurement_mode": "windows",
        **changes,
    }


def run(lab):
    count = 0

    def passed(message):
        nonlocal count
        count += 1
        print("PASS " + message, flush=True)

    lab.start("server")
    p = lab.parent
    p.call(
        "/api/setup",
        "POST",
        {"password": PASSWORD},
        status=403,
        headers={"X-CSRF-Token": ""},
    )
    p.call("/api/setup", "POST", {"password": "short"}, status=422)
    p.csrf = p.call(
        "/api/setup", "POST", {"username": "parent-a", "password": PASSWORD}
    )["csrf"]
    jar = next(
        h.cookiejar for h in p.opener.handlers if isinstance(h, HTTPCookieProcessor)
    )
    cookie = next(iter(jar))
    assert (
        cookie.secure
        and cookie.has_nonstandard_attr("HttpOnly")
        and cookie.get_nonstandard_attr("SameSite") == "lax"
    )
    assert 43190 < cookie.expires - time.time() <= 43200
    db = Database(lab.directory / "server.sqlite3")
    with db.connect(write=True) as c:
        owner = c.execute("SELECT id FROM users WHERE username='parent-a'").fetchone()[
            0
        ]
        create_user(
            c, UserCreate(username="ops-admin", password=PASSWORD, role="admin")
        )
    admin = client(lab, "ops-admin")
    owner_b = admin.call(
        "/api/admin/users", "POST", {"username": "parent-b", "password": PASSWORD}
    )["id"]
    p.call(
        "/api/admin/users",
        "POST",
        {"username": "forbidden", "password": PASSWORD},
        status=403,
    )
    admin.call("/api/parent/overview", status=403)
    admin.call("/api/reports/events", status=403)
    b = client(lab, "parent-b")
    passed("HTTPS Secure/HttpOnly/Lax 12h cookie, CSRF setup and three-role separation")

    cid = p.call(
        "/api/parent/children", "POST", {"name": "Child A private", "age_band": "7-11"}
    )["id"]
    cid2 = p.call(
        "/api/parent/children", "POST", {"name": "Sibling A", "age_band": "6"}
    )["id"]
    bcid = b.call(
        "/api/parent/children", "POST", {"name": "Child B private", "age_band": "12-17"}
    )["id"]
    code = p.pair_code("PC A private", cid)["code"]
    assert len(code) == 8
    body = enrollment(p, code)
    p.call(
        "/api/agent/enroll", "POST", {**body, "child_acknowledged": False}, status=422
    )
    p.call(
        "/api/agent/enroll", "POST", {**body, "token": "client-controlled"}, status=422
    )
    d = p.call("/api/agent/enroll", "POST", body)
    assert p.call("/api/agent/enroll", "POST", body) == d
    p.call(
        "/api/agent/enroll", "POST", {**body, "enrollment_id": str(uuid4())}, status=409
    )
    did, token = d["id"], d["access_token"]
    assert d["owner_id"] == owner and d["child_id"] == cid
    assert 899 < d["access_expires_at"] - time.time() <= 900
    credentials = {
        "access_token",
        "refresh_token",
        "access_expires_at",
        "refresh_expires_at",
        "token_type",
        "policy_key",
        "consent_receipt_id",
    }
    verify_policy(
        {k: v for k, v in d.items() if k not in credentials}, d["policy_key"], did
    )
    with db.connect() as c:
        receipt = dict(
            c.execute(
                "SELECT * FROM consent_receipts WHERE id=?", (d["consent_receipt_id"],)
            ).fetchone()
        )
        assert receipt["owner_id"] == owner and receipt["child_id"] == cid
        assert receipt["parent_at"] <= receipt["child_at"] <= time.time()
        assert (
            "91/2025/QH15" in receipt["legal_basis"]
            and "356/2025" in receipt["legal_basis"]
        )
        assert open_json(receipt["scope"], f"consent:{receipt['id']}:scope")
        assert receipt["fingerprint_hash"] == digest(body["fingerprint"])
        row = c.execute(
            "SELECT name,policy_key FROM devices WHERE id=?", (did,)
        ).fetchone()
        assert (
            row["name"].startswith("aes1:") and d["policy_key"] not in row["policy_key"]
        )
        assert (
            c.execute(
                "SELECT token_hash FROM device_tokens WHERE device_id=?", (did,)
            ).fetchone()[0]
            != token
        )
        assert (
            c.execute("SELECT display_name FROM children WHERE id=?", (cid,))
            .fetchone()[0]
            .startswith("aes1:")
        )
    expired_code = p.pair_code("Expired", cid)["code"]
    with db.connect(write=True) as c:
        c.execute(
            "UPDATE pair_codes SET expires=? WHERE code_hash=?",
            (time.time() - 1, digest(expired_code)),
        )
    p.call("/api/agent/enroll", "POST", enrollment(p, expired_code), status=400)
    passed(
        "enrollment explicit dual acknowledgement, 8-character/10min code, encrypted consent, server token and exact retry"
    )

    d2 = p.call(
        "/api/agent/enroll",
        "POST",
        enrollment(p, p.pair_code("Second PC same child", cid)["code"]),
    )
    foreign = b.call(
        "/api/agent/enroll", "POST", enrollment(b, b.pair_code("PC B", bcid)["code"])
    )
    assert {x["id"] for x in p.call("/api/parent/overview")["devices"]} == {
        did,
        d2["id"],
    }
    assert {x["id"] for x in b.call("/api/parent/overview")["devices"]} == {
        foreign["id"]
    }
    assert {x["id"] for x in p.call("/api/parent/children")["items"]} == {cid, cid2}
    b.call(
        "/api/parent/pair-codes",
        "POST",
        {
            "name": "bad",
            "child_id": cid,
            "parent_acknowledged": True,
            "notice_version": "ogk-2.1",
        },
        status=404,
    )
    b.call(
        "/api/parent/children/" + cid + "/viewer",
        "POST",
        {"username": "stolen", "password": PASSWORD},
        status=404,
    )
    routes = [
        ("/policy", "PUT", {"daily_minutes": 10}),
        ("/schedule", "PUT", {"enabled": False}),
        ("/web-policy", "PUT", {"enabled": False}),
        ("/control-policy", "PUT", {"lock_on_limit": False}),
        ("/family", "PUT", {}),
        ("/preset", "POST", {"age_band": "9-11"}),
        ("/exceptions", "POST", {"id": str(uuid4()), "action": "break"}),
        ("/commands", "POST", {"id": str(uuid4())}),
        ("/apps/" + "a" * 64, "PUT", {"label": "fixture"}),
    ]
    for suffix, method, payload in routes:
        b.call("/api/parent/devices/" + did + suffix, method, payload, status=404)
    b.call("/api/parent/devices/" + did, "DELETE", status=404)
    b.call("/api/parent/audit?device_id=" + did, status=404)
    b.call("/api/reports/events?child_id=" + cid, status=404)
    passed(
        "1 parent:n children:m devices; ownership filtering and cross-parent IDOR denied across every policy route"
    )

    hb = {
        "usage": [],
        "control_ready": True,
        "applications": [{"app_id": "a" * 64, "name": "NOTEPAD.EXE"}],
    }
    p.call("/api/agent/heartbeat", "POST", hb, token=token)
    p.call(
        "/api/agent/heartbeat",
        "POST",
        {
            **hb,
            "applications": [
                {
                    "app_id": "a" * 64,
                    "name": "notepad.exe",
                    "exe_path": "C:\\private\\notepad.exe",
                }
            ],
        },
        token=token,
        status=422,
    )
    assert "exe_path" not in p.call("/api/parent/overview")["applications"][0]
    command = p.call(
        "/api/parent/devices/" + did + "/commands", "POST", {"id": str(uuid4())}
    )
    b.call("/api/parent/commands/" + command["id"] + "/cancel", "POST", {}, status=404)
    p.call("/api/parent/commands/" + command["id"] + "/cancel", "POST", {})
    rid = str(uuid4())
    p.call(
        "/api/agent/requests",
        "POST",
        {"id": rid, "day": today(), "minutes": 5, "reason": "Homework request private"},
        token=token,
    )
    b.call(
        "/api/parent/requests/" + rid + "/decision",
        "POST",
        {"approved": True},
        status=404,
    )
    p.call(
        "/api/agent/requests",
        "POST",
        {"id": rid, "day": today(), "minutes": 5, "reason": "different"},
        token=foreign["access_token"],
        status=409,
    )
    p.call("/api/parent/requests/" + rid + "/decision", "POST", {"approved": True})
    p.call(
        "/api/parent/devices/" + did + "/policy",
        "PUT",
        {"daily_minutes": 30},
        headers={"X-CSRF-Token": "wrong"},
        status=403,
    )
    p.call(
        "/api/parent/devices/" + did + "/policy",
        "PUT",
        {"daily_minutes": 30},
        headers={"Origin": "https://foreign.example"},
        status=403,
    )
    changed = p.call(
        "/api/parent/devices/" + did + "/policy", "PUT", {"daily_minutes": 30}
    )
    assert changed["policy_version"] > d["policy_version"]
    verify_policy(changed, d["policy_key"], did, d["policy_version"])
    with db.connect() as c:
        assert (
            c.execute("SELECT reason FROM requests WHERE id=?", (rid,))
            .fetchone()[0]
            .startswith("aes1:")
        )
    passed(
        "request/command IDOR, CSRF on writes, no executable paths in heartbeat/reports and versioned signed updates"
    )

    event = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "device_id": did,
        "child_id": cid,
        "type": "domain_query",
        "subject": "learning.school.example",
        "duration_sec": 0,
        "policy_id": changed["policy_id"],
    }
    entry = {"idempotency_key": str(uuid4()), "event": event}
    result = p.call("/api/agent/events/batch", "POST", {"items": [entry]}, token=token)
    assert result["accepted"] == [entry["idempotency_key"]]
    assert p.call("/api/agent/events/batch", "POST", {"items": [entry]}, token=token)[
        "duplicates"
    ] == [entry["idempotency_key"]]
    conflict = {**entry, "event": {**event, "subject": "different.example"}}
    fresh = {**entry, "idempotency_key": str(uuid4())}
    p.call(
        "/api/agent/events/batch",
        "POST",
        {"items": [fresh, conflict]},
        token=token,
        status=409,
    )
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
        assert c.execute("SELECT subject FROM events").fetchone()[0].startswith("aes1:")
    p.call(
        "/api/agent/events/batch",
        "POST",
        {"items": [entry]},
        token=foreign["access_token"],
        status=403,
    )
    for field, value in [("child_id", bcid), ("device_id", foreign["id"])]:
        p.call(
            "/api/agent/events/batch",
            "POST",
            {"items": [{**fresh, "event": {**event, field: value}}]},
            token=token,
            status=403,
        )
    p.call(
        "/api/agent/events/batch",
        "POST",
        {"items": [{**fresh, "event": {**event, "policy_id": foreign["policy_id"]}}]},
        token=token,
        status=422,
    )
    for change in [
        {"window_title": "Private"},
        {"subject": "https://school.example/private"},
        {"type": "unknown"},
    ]:
        p.call(
            "/api/agent/events/batch",
            "POST",
            {"items": [{**fresh, "event": {**event, **change}}]},
            token=token,
            status=422,
        )
    a_events = p.call("/api/reports/events")["items"]
    assert (
        len(a_events) == 1
        and set(a_events[0]) == set(event)
        and a_events[0]["subject"] == "school.example"
    )
    assert b.call("/api/reports/events")["items"] == []
    passed(
        "seven-field events, eTLD+1 normalization, encryption, idempotency conflict rollback and device/child/policy binding"
    )

    p.call(
        "/api/parent/children/" + cid + "/viewer",
        "POST",
        {"username": "child-a", "password": PASSWORD},
    )
    child = client(lab, "child-a")
    assert child.call("/api/reports/events")["items"] == a_events
    child.call("/api/reports/events?child_id=" + cid2, status=404)
    child.call("/api/parent/overview", status=403)
    child.call(
        "/api/parent/devices/" + did + "/policy",
        "PUT",
        {"daily_minutes": 15},
        status=403,
    )
    child.call(
        "/api/admin/users",
        "POST",
        {"username": "bad-child", "password": PASSWORD},
        status=403,
    )
    history = p.call("/api/parent/audit?device_id=" + did + "&limit=100")["items"]
    quota = next(r for r in history if r["action"] == "daily_quota")
    assert (
        quota["actor"] == owner
        and quota["role"] == "parent"
        and quota["ip_address"] == "127.0.0.1"
    )
    assert (
        quota["old_value"]["daily_seconds"] == 7200
        and quota["new_value"]["daily_seconds"] == 1800
    )
    assert quota["timestamp"] > 0 and not any(token in json.dumps(r) for r in history)
    assert all(r["owner_id"] == owner_b for r in b.call("/api/parent/audit")["items"])
    assert all(
        r["child_id"] == cid and r["ip_address"] == "hidden-for-child"
        for r in child.call("/api/child/audit")["items"]
    )
    with db.connect() as c:
        assert (
            c.execute("SELECT ip_address FROM audit_logs LIMIT 1")
            .fetchone()[0]
            .startswith("aes1:")
        )
    passed(
        "child-view read-only same event source, sibling isolation and complete actor/IP/old/new audit"
    )

    rotated = p.call(
        "/api/agent/refresh",
        "POST",
        {"device_id": did, "refresh_token": d["refresh_token"]},
    )
    assert (
        rotated["refresh_token"] != d["refresh_token"]
        and rotated["access_token"] != token
    )
    p.call("/api/agent/heartbeat", "POST", {"usage": []}, token=rotated["access_token"])
    p.call(
        "/api/agent/refresh",
        "POST",
        {"device_id": foreign["id"], "refresh_token": rotated["refresh_token"]},
        status=401,
    )
    p.call(
        "/api/agent/refresh",
        "POST",
        {"device_id": did, "refresh_token": d["refresh_token"]},
        status=401,
    )
    p.call(
        "/api/agent/heartbeat",
        "POST",
        {"usage": []},
        token=rotated["access_token"],
        status=401,
    )
    p.call("/api/agent/heartbeat", "POST", {"usage": []}, token=token, status=401)
    p.call(
        "/api/agent/refresh",
        "POST",
        {"device_id": did, "refresh_token": rotated["refresh_token"]},
        status=401,
    )
    with db.connect() as c:
        assert (
            c.execute(
                "SELECT COUNT(*) FROM revocations WHERE reason='refresh_reuse'"
            ).fetchone()[0]
            > 0
        )
    passed(
        "rotating refresh, device binding and replay revocation of the entire token family"
    )

    async def removal():
        async with connect(
            f"wss://127.0.0.1:{lab.server_port}/ws/agent",
            ssl=lab.context,
            proxy=None,
            additional_headers={"Authorization": "Bearer " + d2["access_token"]},
        ) as ws:
            await asyncio.wait_for(ws.recv(), 2)
            await asyncio.to_thread(p.call, "/api/parent/devices/" + d2["id"], "DELETE")
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                try:
                    await asyncio.wait_for(ws.recv(), 3)
                except ConnectionClosed as e:
                    assert e.rcvd.code == 1008
                    return
            raise AssertionError("Revoked WebSocket remained authorized")

    asyncio.run(removal())
    p.call(
        "/api/agent/heartbeat",
        "POST",
        {"usage": []},
        token=d2["access_token"],
        status=401,
    )
    p.call(
        "/api/agent/refresh",
        "POST",
        {"device_id": d2["id"], "refresh_token": d2["refresh_token"]},
        status=401,
    )
    with db.connect() as c:
        assert c.execute(
            "SELECT withdrawn_at FROM consent_receipts WHERE device_id=?", (d2["id"],)
        ).fetchone()[0]
    passed(
        "device removal revokes access/refresh, withdraws consent and closes an already-open WSS connection"
    )

    with patch.dict("os.environ", {"MMT_SERVER_CA": str(lab.ca)}):
        agent = Agent(lab.directory / "agent21.db", p.url)
    agent.pair(p.pair_code("Agent refresh demo", cid)["code"], True)
    with agent.db.connect(write=True) as c:
        identity = agent.get(c, "identity")
        old = identity["refresh_token"]
        identity["access_expires_at"] = 0
        agent.put(c, "identity", identity)
    agent.sync()
    assert not agent.error, agent.error
    with agent.db.connect() as c:
        identity = agent.get(c, "identity")
        assert identity["refresh_token"] != old
        assert (
            identity["access_token"]
            not in c.execute(
                "SELECT value FROM settings WHERE key='identity'"
            ).fetchone()[0]
        )
    new = p.call(
        "/api/parent/devices/" + identity["device_id"] + "/policy",
        "PUT",
        {"daily_minutes": 44},
    )
    agent.sync()
    assert agent.snapshot()["daily_seconds"] == 2640
    with patch.dict("os.environ", {"MMT_SERVER_CA": str(lab.ca)}):
        restarted = Agent(lab.directory / "agent21.db", p.url)
    assert (
        restarted.snapshot()["paired"] and restarted.snapshot()["daily_seconds"] == 2640
    )
    passed(
        "actual agent automatically refreshes, encrypts credentials and verifies signed persisted cache after restart"
    )

    # Re-enrollment binds the exact device, preserves data, rotates the policy key.
    code = p.pair_code("PC A rebind", cid, target_device_id=did)["code"]
    payload = enrollment(p, code, expected_device_id=foreign["id"])
    p.call("/api/agent/enroll", "POST", payload, status=409)
    fresh_device = p.call(
        "/api/agent/enroll", "POST", {**payload, "expected_device_id": did}
    )
    assert (
        fresh_device["id"] == did
        and fresh_device["policy_version"] > changed["policy_version"]
    )
    assert (
        fresh_device["policy_key"] != d["policy_key"]
        and len(p.call("/api/reports/events")["items"]) == 1
    )
    with db.connect(write=True) as c:
        c.execute(
            "UPDATE device_tokens SET expires=? WHERE token_hash=?",
            (time.time() - 1, digest(fresh_device["access_token"])),
        )
    p.call(
        "/api/agent/heartbeat",
        "POST",
        {"usage": []},
        token=fresh_device["access_token"],
        status=401,
    )
    p.call(
        "/api/agent/refresh",
        "POST",
        {"device_id": did, "refresh_token": fresh_device["refresh_token"]},
    )
    old_cookie = next(iter(jar)).value
    p.call("/api/logout", "POST", {})
    p.call(
        "/api/parent/overview",
        headers={"Cookie": "mmt_parent=" + old_cookie},
        status=401,
    )
    with db.connect() as c:
        assert not c.execute(
            "SELECT 1 FROM sessions WHERE token_hash=?", (digest(old_cookie),)
        ).fetchone()
    passed(
        "re-enrollment preserves device/history and advances policy; expired access denied and logout invalidates server session"
    )
    return count


def lock_and_legacy(lab):
    lab.start("server")
    p = lab.parent
    p.csrf = p.call("/api/setup", "POST", {"password": PASSWORD})["csrf"]
    db = Database(lab.directory / "server.sqlite3")
    salt = secrets.token_bytes(16)
    legacy = (
        salt.hex()
        + ":"
        + hashlib.pbkdf2_hmac("sha256", b"legacy-password", salt, 600000).hex()
    )
    with db.connect(write=True) as c:
        c.execute("UPDATE users SET password_hash=?", (legacy,))
    p.call("/api/logout", "POST", {})
    p.csrf = p.call("/api/login", "POST", {"password": "legacy-password"})["csrf"]
    with db.connect() as c:
        updated = c.execute("SELECT password_hash FROM users").fetchone()[0]
        assert updated.startswith("scrypt$") and verify_password(
            "legacy-password", updated
        )
    p.call("/api/logout", "POST", {})
    for _ in range(5):
        p.call("/api/login", "POST", {"password": "wrong-password"}, status=401)
    with db.connect() as c:
        u = c.execute("SELECT * FROM users").fetchone()
        assert (
            u["failed_attempts"] == 5 and 897 < u["locked_until"] - time.time() <= 900
        )
    lab.stop("server")
    lab.start("server")
    p.call("/api/login", "POST", {"password": "legacy-password"}, status=423)
    with db.connect(write=True) as c:
        c.execute("UPDATE users SET locked_until=?", (time.time() - 1,))
    p.csrf = p.call("/api/login", "POST", {"password": "legacy-password"})["csrf"]
    with db.connect() as c:
        assert c.execute("SELECT failed_attempts,locked_until FROM users").fetchone()[
            :
        ] == (0, 0)
    print(
        "PASS legacy PBKDF2 login upgrades to scrypt; five failures persist 15min lock across restart and expiry resets it",
        flush=True,
    )
    # Reset IP limiter by server restart, then demonstrate it counts unknown users too.
    lab.stop("server")
    lab.start("server")
    anon = client(lab)
    for _ in range(10):
        anon.call(
            "/api/login",
            "POST",
            {"username": "unknown", "password": PASSWORD},
            status=401,
        )
    anon.call(
        "/api/login", "POST", {"username": "unknown", "password": PASSWORD}, status=429
    )
    print(
        "PASS per-IP rate limit rejects the eleventh attempt without relying on account existence",
        flush=True,
    )
    return 2


def main():
    total = 0
    for fn in (run, lock_and_legacy):
        with tempfile.TemporaryDirectory(prefix="ogk-security21-") as folder:
            lab = SecureLab(folder)
            try:
                total += fn(lab)
            except Exception:
                print(
                    (Path(folder) / "server.log").read_text()[-5000:], file=sys.stderr
                )
                raise
            finally:
                lab.close()
    print(
        f"Phase 2.1 security checks passed ({total} groups; real HTTPS/WSS, isolated fixture databases).",
        flush=True,
    )


if __name__ == "__main__":
    main()
