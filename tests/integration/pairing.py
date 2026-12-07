"""Real HTTP integration checks. Uses temporary databases and free local ports.

Run with the project Python. No running demo or test-only dependency is needed.
"""

from datetime import date, timedelta
from http.cookiejar import CookieJar
from pathlib import Path
import json
import base64
import os
import secrets
import socket
from contextlib import closing
import sqlite3
import subprocess
import sys
import tempfile
import time
import psutil
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from shared.common import today


class Client:
    def __init__(self, url):
        self.url, self.csrf = url, ""
        self.opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))

    def call(self, path, method="GET", body=None, status=200, token=None, headers=None):
        if path in ("/api/setup", "/api/login"):
            self.csrf = self.call("/api/session")["csrf"]
        request_headers = {
            "Content-Type": "application/json",
            "X-CSRF-Token": self.csrf,
        }
        if token:
            request_headers["Authorization"] = f"Bearer {token}"
        request_headers.update(headers or {})
        request = Request(
            self.url + path,
            None if body is None else json.dumps(body).encode(),
            request_headers,
            method=method,
        )
        try:
            response = self.opener.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
            assert response.status == status, (
                f"{method} {path}: expected {status}, got {response.status}: {payload!r}"
            )
            return json.loads(payload) if payload else None

    def pair_code(self, name, child_id=None, target_device_id=None):
        if not child_id:
            child_id = self.call(
                "/api/parent/children", "POST", {"name": name, "age_band": "7-11"}
            )["id"]
        return self.call(
            "/api/parent/pair-codes",
            "POST",
            {
                "name": name,
                "child_id": child_id,
                "target_device_id": target_device_id,
                "parent_acknowledged": True,
                "notice_version": "ogk-2.1",
            },
        )


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def eventually(predicate, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = predicate()
            if result:
                return result
        except (URLError, OSError):
            pass
        time.sleep(0.2)
    raise AssertionError("Timed out waiting for expected state")


class Lab:
    def __init__(self, directory):
        os.environ.setdefault(
            "OGK_MASTER_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode()
        )
        os.environ.setdefault(
            "OGK_AGENT_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode()
        )
        self.directory = Path(directory)
        self.server_port, self.agent_port = free_port(), free_port()
        while self.agent_port == self.server_port:
            self.agent_port = free_port()
        self.parent = Client(f"http://127.0.0.1:{self.server_port}")
        self.child = Client(f"http://127.0.0.1:{self.agent_port}")
        self.environment = {
            **os.environ,
            "OGK_DEV_INSECURE_COOKIE": "1",
            "MMT_SERVER_DB": str(self.directory / "server.sqlite3"),
            "MMT_AGENT_DB": str(self.directory / "agent.sqlite3"),
            "MMT_SERVER_URL": self.parent.url,
        }
        self.processes, self.logs = {}, []

    def start(self, name):
        module, port = (
            ("server.main:app", self.server_port)
            if name == "server"
            else ("agent.main:app", self.agent_port)
        )
        log = open(self.directory / f"{name}.log", "ab")
        self.logs.append(log)
        self.processes[name] = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                module,
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
            ],
            cwd=ROOT,
            env=self.environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        client, path = (
            (self.parent, "/health") if name == "server" else (self.child, "/api/state")
        )
        eventually(lambda: client.call(path), timeout=15)

    def stop(self, name):
        process = self.processes.get(name)
        if process and process.poll() is None:
            # A Windows venv launcher may own a separate uvicorn interpreter.
            # Release its sockets and log handles before restarting the fixture.
            if os.name == "nt":
                for child in psutil.Process(process.pid).children(recursive=True):
                    try:
                        child.terminate()
                        child.wait(timeout=5)
                    except psutil.NoSuchProcess:
                        pass
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def close(self):
        for name in reversed(list(self.processes)):
            self.stop(name)
        for log in self.logs:
            log.close()


def run(lab):
    p, c = lab.parent, lab.child
    completed = []

    def passed(message):
        completed.append(message)
        print(f"PASS {message}", flush=True)

    lab.start("server")
    lab.start("agent")
    p.call("/api/parent/overview", status=401)
    assert p.call("/api/session")["setup_required"]
    p.call(
        "/api/setup",
        "POST",
        {"password": "coursework-pass-123"},
        status=403,
        headers={"Origin": "https://untrusted.example"},
    )
    session = p.call("/api/setup", "POST", {"password": "coursework-pass-123"})
    p.csrf = session["csrf"]
    p.call("/api/setup", "POST", {"password": "different-password"}, status=409)
    p.call(
        "/api/parent/pair-codes",
        "POST",
        {"name": "Should not exist"},
        status=403,
        headers={"X-CSRF-Token": "wrong"},
    )
    passed("parent authentication, single setup, origin and CSRF checks")

    enrollment = {
        "code": "00000000",
        "enrollment_id": str(uuid4()),
        "fingerprint": secrets.token_hex(32),
        "child_acknowledged": True,
        "notice_version": "ogk-2.1",
    }
    p.call("/api/agent/enroll", "POST", enrollment, status=400)
    code = p.pair_code("Protocol test")["code"]
    enrollment["code"] = code
    device = p.call("/api/agent/enroll", "POST", enrollment)
    assert p.call("/api/agent/enroll", "POST", enrollment)["id"] == device["id"]
    p.call(
        "/api/agent/enroll",
        "POST",
        {
            **enrollment,
            "enrollment_id": str(uuid4()),
            "fingerprint": secrets.token_hex(32),
            "child_acknowledged": True,
            "notice_version": "ogk-2.1",
        },
        status=409,
    )
    p.call("/api/agent/heartbeat", "POST", {"usage": []}, status=401)
    passed("one-use pairing and safe retry after a lost enrollment response")

    token = device["access_token"]
    heartbeat = {"usage": [{"day": today(), "seconds": 61}]}
    p.call("/api/agent/heartbeat", "POST", heartbeat, token=token)
    assert (
        p.call("/api/agent/heartbeat", "POST", heartbeat, token=token)["policy"][
            "used_seconds"
        ]
        == 61
    )
    heartbeat["usage"][0]["seconds"] = 1
    assert (
        p.call("/api/agent/heartbeat", "POST", heartbeat, token=token)["policy"][
            "used_seconds"
        ]
        == 61
    )
    tomorrow = (date.fromisoformat(today()) + timedelta(days=1)).isoformat()
    p.call(
        "/api/agent/heartbeat",
        "POST",
        {"usage": [{"day": tomorrow, "seconds": 1}]},
        token=token,
        status=422,
    )
    p.call(
        f"/api/parent/devices/{device['id']}/policy",
        "PUT",
        {"daily_minutes": 0},
        status=422,
    )
    passed("cumulative usage retry does not double-count; invalid quota/date rejected")

    request = {
        "id": str(uuid4()),
        "day": today(),
        "minutes": 20,
        "reason": "Complete homework",
    }
    p.call("/api/agent/requests", "POST", request, token=token)
    p.call("/api/agent/requests", "POST", request, token=token)
    p.call(
        "/api/agent/requests",
        "POST",
        {**request, "minutes": 30},
        token=token,
        status=409,
    )
    decision_url = f"/api/parent/requests/{request['id']}/decision"
    p.call(decision_url, "POST", {"approved": True})
    p.call(decision_url, "POST", {"approved": True})
    p.call(decision_url, "POST", {"approved": False}, status=409)
    assert (
        p.call("/api/agent/heartbeat", "POST", {"usage": []}, token=token)["policy"][
            "bonus_seconds"
        ]
        == 1200
    )
    passed("request deduplication and approval retry grant extra time exactly once")

    child_code = p.pair_code("Máy học của An")["code"]
    c.csrf = c.call("/api/state")["csrf"]
    c.call(
        "/api/pair",
        "POST",
        {"code": child_code, "child_acknowledged": True},
        headers={"X-CSRF-Token": "wrong"},
        status=403,
    )
    c.call("/api/pair", "POST", {"code": child_code, "child_acknowledged": True})
    state = c.call("/api/state")
    assert state["paired"] and state["online"]
    child_device = next(
        d
        for d in p.call("/api/parent/overview")["devices"]
        if d["name"] == "Máy học của An"
    )
    assert child_device["online"]
    p.call(
        f"/api/parent/devices/{child_device['id']}/policy", "PUT", {"daily_minutes": 1}
    )
    eventually(lambda: c.call("/api/state")["daily_seconds"] == 60)
    c.call("/api/timer", "POST", {"active": True})
    eventually(lambda: c.call("/api/state")["used_seconds"] >= 2)
    passed("real child agent pairs, sends heartbeat, receives quota and counts seconds")

    # Stop server: child keeps cached policy and durable outgoing requests.
    lab.stop("server")
    old = c.call("/api/state")["used_seconds"]
    c.call(
        "/api/requests", "POST", {"minutes": 5, "reason": "Con cần hoàn thành bài tập"}
    )
    eventually(lambda: c.call("/api/state")["used_seconds"] > old)
    assert c.call("/api/state")["requests"][0]["status"] == "queued"
    eventually(lambda: c.call("/api/state")["error"])
    lab.start("server")
    eventually(
        lambda: any(
            r["reason"] == "Con cần hoàn thành bài tập"
            for r in p.call("/api/parent/overview")["requests"]
        )
    )
    child_request = next(
        r
        for r in p.call("/api/parent/overview")["requests"]
        if r["device_id"] == child_device["id"]
    )
    p.call(
        f"/api/parent/requests/{child_request['id']}/decision",
        "POST",
        {"approved": True},
    )
    eventually(lambda: c.call("/api/state")["bonus_seconds"] == 300)
    passed("server restart preserves data; offline request and usage resynchronize")

    # A child token cannot overwrite or inspect another child's request.
    p.call(
        "/api/agent/requests",
        "POST",
        {
            "id": child_request["id"],
            "day": today(),
            "minutes": 5,
            "reason": child_request["reason"],
        },
        token=token,
        status=409,
    )
    assert all(
        r["id"] != child_request["id"]
        for r in p.call("/api/agent/heartbeat", "POST", {"usage": []}, token=token)[
            "requests"
        ]
    )
    passed("device token isolation")

    c.call("/api/timer", "POST", {"active": False})
    saved = c.call("/api/state")["used_seconds"]
    lab.stop("agent")
    lab.start("agent")
    state = c.call("/api/state")
    c.csrf = state["csrf"]
    assert state["paired"] and not state["active"] and state["used_seconds"] == saved
    eventually(lambda: c.call("/api/state")["online"])
    passed(
        "agent restart preserves pairing, usage and requests; counter restarts paused"
    )

    # Expiry and rejection rules use actual APIs against isolated DB fixtures.
    expired_code = p.pair_code("Expired pairing")["code"]
    with closing(sqlite3.connect(lab.environment["MMT_SERVER_DB"])) as connection, connection:
        connection.execute("UPDATE pair_codes SET expires=0 WHERE device_id IS NULL")
        connection.execute(
            "UPDATE devices SET last_seen=? WHERE id=?",
            (time.time() - 130, device["id"]),
        )
    p.call(
        "/api/agent/enroll",
        "POST",
        {
            **enrollment,
            "code": expired_code,
            "fingerprint": secrets.token_hex(32),
            "child_acknowledged": True,
            "notice_version": "ogk-2.1",
        },
        status=400,
    )
    assert not next(
        d for d in p.call("/api/parent/overview")["devices"] if d["id"] == device["id"]
    )["online"]
    rejected = {
        "id": str(uuid4()),
        "day": today(),
        "minutes": 10,
        "reason": "Another request",
    }
    p.call("/api/agent/requests", "POST", rejected, token=token)
    p.call(
        f"/api/parent/requests/{rejected['id']}/decision", "POST", {"approved": False}
    )
    assert (
        p.call("/api/agent/heartbeat", "POST", {"usage": []}, token=token)["policy"][
            "bonus_seconds"
        ]
        == 1200
    )
    yesterday = (date.fromisoformat(today()) - timedelta(days=1)).isoformat()
    stale = {**rejected, "id": str(uuid4()), "day": yesterday}
    assert (
        p.call("/api/agent/requests", "POST", stale, token=token)["status"] == "expired"
    )
    p.call(
        f"/api/parent/requests/{stale['id']}/decision",
        "POST",
        {"approved": True},
        status=409,
    )
    passed("pair-code expiry, stale-heartbeat offline status, rejection and day expiry")

    p.call("/api/logout", "POST", {})
    p.call("/api/parent/overview", status=401)
    p.call("/api/login", "POST", {"password": "wrong-password"}, status=401)
    p.csrf = p.call("/api/login", "POST", {"password": "coursework-pass-123"})["csrf"]
    assert len(p.call("/api/parent/overview")["devices"]) == 2
    passed("logout invalidates session; password login restores access to saved data")

    subprocess.run(
        [sys.executable, str(ROOT / "scripts/check_server.py"), "--url", p.url],
        check=True,
        cwd=ROOT,
    )
    passed("all five M1 HTTP checks still pass")
    print(f"M2 integration passed ({len(completed)} groups).", flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix="mmt-check-") as directory:
        lab = Lab(directory)
        try:
            run(lab)
            return 0
        except Exception as error:
            print(f"FAIL: {error}", file=sys.stderr)
            for path in Path(directory).glob("*.log"):
                print(
                    path.name, path.read_text(errors="replace")[-5000:], file=sys.stderr
                )
            return 1
        finally:
            lab.close()


if __name__ == "__main__":
    raise SystemExit(main())
