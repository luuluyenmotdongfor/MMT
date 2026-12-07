"""Real HTTP app/schedule integration with fake Windows foreground and actions.

Uses temporary databases. Never closes an application or locks the host.
"""

from datetime import date, timedelta
from pathlib import Path
import secrets
from contextlib import closing
import sqlite3
import sys
import tempfile
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent.apps import AppTracker
from agent.core import Agent
from agent.enforcement import Enforcer
from shared.common import today
from tests.integration.pairing import Client, Lab
from tests.integration.enforcement import FakeActivity, FakeNotice

APP_ID = "a" * 64
PROTECTED_ID = "b" * 64


class FakeApps:
    def __init__(self):
        self.value = {
            "app_id": APP_ID,
            "name": "fixture-game.exe",
            "exe_path": r"C:\Fixture\game.exe",
            "protected_reason": "",
            "pid": 100,
            "born": 1.0,
        }
        self.running, self.closed = True, []

    def foreground(self):
        return dict(self.value) if self.running else None

    def alive(self, target):
        return self.running and (target["pid"], target["born"]) == (
            self.value["pid"],
            self.value["born"],
        )

    def targets(self, app_ids):
        return (
            [dict(self.value)]
            if self.running and self.value["app_id"] in app_ids
            else []
        )

    def close(self, target):
        assert self.alive(target)
        self.closed.append(target)
        self.running = False


def run(lab):
    lab.start("server")
    parent = lab.parent
    parent.csrf = parent.call(
        "/api/setup", "POST", {"password": "applications-test-password"}
    )["csrf"]
    code = parent.pair_code("Synthetic Windows app fixture")["code"]
    activity, provider, lock_calls = FakeActivity(), FakeApps(), []
    path = lab.directory / "windows-apps.sqlite3"
    agent = Agent(path, parent.url, mode="windows", activity=activity)
    agent.apps = AppTracker(agent, provider)
    agent.enforcer = control = Enforcer(
        agent, FakeNotice(), lambda: lock_calls.append("fake lock")
    )
    agent.pair(code, True)
    for _ in range(4):
        agent.tick()
    agent.sync()
    assert not agent.error, agent.error
    with agent.db.connect() as connection:
        identity = agent.get(connection, "identity", {})
    token, device_id = identity["access_token"], identity["device_id"]
    app_endpoint = f"/api/parent/devices/{device_id}/apps/{APP_ID}"
    schedule_endpoint = f"/api/parent/devices/{device_id}/schedule"
    rule = {
        "label": "Fixture game",
        "category": "game",
        "enabled": True,
        "blocked": True,
    }

    def heartbeat(body, status=200, bearer=token):
        return parent.call(
            "/api/agent/heartbeat", "POST", body, token=bearer, status=status
        )

    def inventory():
        return parent.call("/api/parent/overview")["applications"]

    stranger = Client(parent.url)
    stranger.call(app_endpoint, "PUT", rule, status=401)
    stranger.call(schedule_endpoint, "PUT", {"enabled": False}, status=401)
    parent.call(
        app_endpoint, "PUT", rule, headers={"X-CSRF-Token": "wrong"}, status=403
    )
    parent.call(
        schedule_endpoint,
        "PUT",
        {"enabled": False},
        headers={"Origin": "https://evil.example"},
        status=403,
    )
    parent.call(app_endpoint, "PUT", {**rule, "shell": "unsupported"}, status=422)
    assert inventory()[0]["app_id"] == APP_ID
    assert inventory()[0]["rule"] is None
    print(
        "PASS app discovery, disabled defaults, authenticated policy writes and CSRF/origin",
        flush=True,
    )

    def enroll(name, mode):
        code = parent.pair_code(name)["code"]
        bearer = secrets.token_urlsafe(32)
        device = parent.call(
            "/api/agent/enroll",
            "POST",
            {
                "code": code,
                "enrollment_id": str(uuid4()),
                "fingerprint": secrets.token_hex(32),
                "child_acknowledged": True,
                "notice_version": "ogk-2.1",
                "measurement_mode": mode,
            },
        )
        return device["id"], device["access_token"]

    foreign_id, foreign_token = enroll("Other Windows fixture", "windows")
    demo_id, demo_token = enroll("Demo fixture", "demo")
    app_data = {
        key: provider.value[key] for key in ("app_id", "name", "protected_reason")
    }
    usage = {"app_id": APP_ID, "day": today(), "seconds": 120}
    heartbeat({"app_usage": [usage]}, status=409, bearer=foreign_token)
    heartbeat({"applications": [app_data]}, status=409, bearer=demo_token)
    parent.call(
        f"/api/parent/devices/{demo_id}/schedule", "PUT", {"enabled": False}, status=409
    )
    parent.call(
        f"/api/parent/devices/{foreign_id}/apps/{APP_ID}", "PUT", rule, status=404
    )
    heartbeat({"applications": [app_data]}, bearer=foreign_token)
    parent.call(app_endpoint, "PUT", rule)
    assert heartbeat({}, bearer=foreign_token)["policy"]["app_rules"] == []
    print(
        "PASS separate device ownership for identical hashes; demo rejects Windows app data",
        flush=True,
    )

    protected = {
        **app_data,
        "app_id": PROTECTED_ID,
        "name": "protected.exe",
        "protected_reason": "Protected test fixture",
    }
    heartbeat({"applications": [protected]})
    protected_endpoint = f"/api/parent/devices/{device_id}/apps/{PROTECTED_ID}"
    parent.call(protected_endpoint, "PUT", rule, status=409)
    parent.call(
        protected_endpoint, "PUT", {"label": "Browser fixture", "category": "browser"}
    )
    heartbeat({"applications": [app_data, app_data]}, status=422)
    heartbeat({"app_usage": [usage, usage]}, status=422)
    tomorrow = (date.fromisoformat(today()) + timedelta(days=1)).isoformat()
    heartbeat({"app_usage": [{**usage, "day": tomorrow}]}, status=422)
    # An invalid usage entry must roll back the catalogue update in the same transaction.
    before = next(
        row
        for row in inventory()
        if row["device_id"] == device_id and row["app_id"] == APP_ID
    )["name"]
    heartbeat(
        {
            "applications": [{**app_data, "name": "must-roll-back.exe"}],
            "app_usage": [{**usage, "app_id": "c" * 64}],
        },
        status=409,
    )
    after = next(
        row
        for row in inventory()
        if row["device_id"] == device_id and row["app_id"] == APP_ID
    )["name"]
    assert before == after
    print(
        "PASS protected app guard, duplicate/future input checks and atomic heartbeat rollback",
        flush=True,
    )

    yesterday = (date.fromisoformat(today()) - timedelta(days=1)).isoformat()
    body = {
        "app_usage": [
            usage,
            {**usage, "day": yesterday, "seconds": 60},
            {**usage, "app_id": PROTECTED_ID, "seconds": 30},
        ]
    }
    for _ in range(2):
        heartbeat(body)
    heartbeat({"app_usage": [{**usage, "seconds": 1}]})
    rows = [row for row in inventory() if row["device_id"] == device_id]
    game = next(row for row in rows if row["app_id"] == APP_ID)
    assert game["used_seconds"] == 120 and game["week_seconds"] == 180
    assert sum(row["week_seconds"] for row in rows) == 210
    agent.sync()
    assert not agent.error, agent.error
    assert agent.apps.snapshot()["items"][0]["used_seconds"] == 120
    print(
        "PASS cumulative app totals, seven-day report and server-to-agent MAX reconciliation",
        flush=True,
    )

    overnight = {
        "enabled": True,
        "windows": [{"days": [5, 6], "start": 1320, "end": 60}],
    }
    assert parent.call(schedule_endpoint, "PUT", overnight) == overnight
    for bad in (
        {"enabled": True},
        {"enabled": True, "windows": [{"days": [True], "start": 0, "end": 1440}]},
        {"enabled": True, "windows": [{"days": [0], "start": 60, "end": 60}]},
    ):
        parent.call(schedule_endpoint, "PUT", bad, status=422)
    agent.sync()
    assert agent.snapshot()["schedule_policy"] == overnight
    parent.call(schedule_endpoint, "PUT", {"enabled": False})
    # Quota and schedule are independent optional controls on each app.
    timed = {
        **rule,
        "blocked": False,
        "daily_minutes": 2,
        "schedule": {"enabled": False},
    }
    parent.call(app_endpoint, "PUT", timed)
    agent.sync()
    assert agent.apps.snapshot()["items"][0]["restriction"]
    control.step()
    assert control.pending["kind"] == "app"
    parent.call(app_endpoint, "PUT", {**timed, "enabled": False})
    agent.sync()
    control.step()
    assert control.pending is None and not provider.closed
    print(
        "PASS weekly/overnight schedule sync, strict validation, app quota and policy cancellation",
        flush=True,
    )

    parent.call(app_endpoint, "PUT", rule)
    agent.sync()
    lab.stop("server")
    control.step()
    control.step()  # The fake desktop acknowledges display; countdown can now start.
    assert control.pending["deadline"] is not None
    control.pending["deadline"] = time.monotonic() - 0.01
    control.step()
    assert len(provider.closed) == 1
    control.step()
    assert control.history()[0]["status"] == "closed" and not lock_calls
    restarted = Agent(path, parent.url, mode="windows", activity=FakeActivity())
    restarted.apps = AppTracker(restarted, provider)
    restarted.enforcer = Enforcer(
        restarted, FakeNotice(), lambda: lock_calls.append("unexpected replay")
    )
    assert restarted.apps.snapshot()["items"][0]["used_seconds"] == 120
    assert restarted.apps.snapshot()["items"][0]["rule"]["blocked"]
    assert restarted.enforcer.pending is None
    lab.start("server")
    restarted.sync()
    assert not restarted.error, restarted.error
    assert len(provider.closed) == 1 and not lock_calls
    with closing(sqlite3.connect(lab.environment["MMT_SERVER_DB"])) as connection, connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM control_audit WHERE action='app_rule'"
            ).fetchone()[0]
            >= 4
        )
    print(
        "PASS cached offline app enforcement, confirmed fake close, restart and durable policies/audit",
        flush=True,
    )
    print(
        "0.5 HTTP checks passed (6 groups; no native Windows action was executed).",
        flush=True,
    )


def main():
    with tempfile.TemporaryDirectory(prefix="mmt-v05-") as directory:
        lab = Lab(directory)
        try:
            run(lab)
            return 0
        except Exception as error:
            print(f"FAIL: {type(error).__name__}: {error}", file=sys.stderr)
            return 1
        finally:
            lab.close()


if __name__ == "__main__":
    raise SystemExit(main())
