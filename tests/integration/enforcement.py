"""Real HTTP command tests with FAKE Windows input, popup and lock action.

Never locks the test machine. Countdown timing itself is covered by unit tests;
this integration check advances the fake deadline to keep the check quick.
"""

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
from agent.activity import ActivitySample
from agent.core import Agent
from agent.enforcement import Enforcer
from tests.integration.pairing import Client, Lab


class FakeActivity:
    at = 0
    state = "active"

    def sample(self):
        self.at += 1
        return ActivitySample(self.state, 0, self.at, self.at)


class FakeNotice:
    ready, error, shown = True, "", ""

    def send(self, payload):
        self.shown = payload.get("id", "")

    def acknowledged(self, notice_id):
        return self.shown == notice_id

    def poll_events(self):
        return []


def run(lab):
    lab.start("server")
    parent = lab.parent
    parent.csrf = parent.call(
        "/api/setup", "POST", {"password": "control-test-password"}
    )["csrf"]
    code = parent.pair_code("Fake Windows input - test only")["code"]
    probe = FakeActivity()
    agent = Agent(
        lab.directory / "windows-agent.sqlite3",
        parent.url,
        mode="windows",
        activity=probe,
    )
    calls = []
    agent.enforcer = control = Enforcer(
        agent, FakeNotice(), lambda: calls.append("fake lock")
    )
    agent.pair(code, True)
    agent.tick()
    agent.sync()
    device_id = parent.call("/api/parent/overview")["devices"][0]["id"]
    endpoint = f"/api/parent/devices/{device_id}/commands"

    def current(command_id):
        return next(
            row
            for row in parent.call("/api/parent/overview")["commands"]
            if row["id"] == command_id
        )

    def step():
        agent.tick()
        control.step()

    def issue(command_id=None):
        command_id = command_id or str(uuid4())
        parent.call(endpoint, "POST", {"id": command_id})
        agent.sync()
        step()
        return command_id

    stranger = Client(parent.url)
    stranger.call(endpoint, "POST", {"id": str(uuid4())}, status=401)
    parent.call(
        endpoint,
        "POST",
        {"id": str(uuid4())},
        headers={"X-CSRF-Token": "wrong"},
        status=403,
    )
    parent.call(
        endpoint,
        "POST",
        {"id": str(uuid4())},
        headers={"Origin": "https://evil.example"},
        status=403,
    )
    parent.call(
        endpoint, "POST", {"id": str(uuid4()), "shell": "forbidden"}, status=422
    )
    assert not agent.snapshot()["lock_on_limit"]
    print(
        "PASS authenticated fixed lock command, CSRF/origin; quota lock defaults OFF",
        flush=True,
    )

    foreign_code = parent.pair_code("Other fixture")["code"]
    foreign_token = secrets.token_urlsafe(32)
    foreign = parent.call(
        "/api/agent/enroll",
        "POST",
        {
            "code": foreign_code,
            "enrollment_id": str(uuid4()),
            "fingerprint": secrets.token_hex(32),
            "child_acknowledged": True,
            "notice_version": "ogk-2.1",
        },
    )
    foreign_token = foreign["access_token"]
    parent.call(
        f"/api/parent/devices/{foreign['id']}/commands",
        "POST",
        {"id": str(uuid4())},
        status=409,
    )
    parent.call(
        f"/api/parent/devices/{foreign['id']}/control-policy",
        "PUT",
        {"lock_on_limit": True},
        status=409,
    )
    command_id = issue()
    replay = parent.call(endpoint, "POST", {"id": command_id})
    assert replay["id"] == command_id
    parent.call(endpoint, "POST", {"id": str(uuid4())}, status=409)
    parent.call(
        "/api/agent/heartbeat",
        "POST",
        {
            "command_results": [
                {"id": command_id, "status": "locked", "detail": "foreign"}
            ]
        },
        token=foreign_token,
        status=409,
    )
    agent.sync()
    assert current(command_id)["status"] == "warning"
    print(
        "PASS command replay, one pending command, demo rejection and device-token isolation",
        flush=True,
    )

    parent.call(f"/api/parent/commands/{command_id}/cancel", "POST", {})
    assert current(command_id)["status"] == "cancel_requested"
    agent.sync()
    assert control.pending is None
    agent.sync()
    assert current(command_id)["status"] == "cancelled" and not calls
    print(
        "PASS parent cancellation reaches agent and receives durable acknowledgement",
        flush=True,
    )

    command_id = issue()
    step()  # Acknowledged fake popup starts the 30-second deadline.
    assert control.pending["deadline"] is not None
    control.pending["deadline"] = (
        time.monotonic() - 0.01
    )  # Only the test skips the wait.
    step()
    agent.sync()
    assert current(command_id)["status"] == "requested" and len(calls) == 1
    probe.state = "locked"
    step()
    agent.sync()
    assert current(command_id)["status"] == "locked"
    parent.call(endpoint, "POST", {"id": command_id})
    agent.sync()
    step()
    assert len(calls) == 1
    print(
        "PASS requested differs from confirmed lock; retry does not repeat fake native action",
        flush=True,
    )

    probe.state = "active"
    step()
    agent.sync()
    command_id = issue()
    agent.sync()
    restarted = Agent(
        lab.directory / "windows-agent.sqlite3",
        parent.url,
        mode="windows",
        activity=probe,
    )
    restarted.enforcer = Enforcer(
        restarted, FakeNotice(), lambda: calls.append("unexpected replay")
    )
    restarted.sync()
    assert current(command_id)["status"] == "cancelled"
    lab.stop("server")
    lab.start("server")
    assert current(command_id)["status"] == "cancelled"
    assert len(calls) == 1
    print(
        "PASS agent/server restart preserves receipts and never replays a pending warning",
        flush=True,
    )

    agent, control = restarted, restarted.enforcer
    parent.call(
        f"/api/parent/devices/{device_id}/control-policy",
        "PUT",
        {"lock_on_limit": True},
    )
    agent.sync()
    assert agent.snapshot()["lock_on_limit"]
    step()
    agent.sync()
    command_id = issue()
    with closing(sqlite3.connect(lab.environment["MMT_SERVER_DB"])) as connection, connection:
        connection.execute("UPDATE commands SET expires=0 WHERE id=?", (command_id,))
    agent.sync()
    agent.sync()
    assert current(command_id)["status"] == "expired" and len(calls) == 1
    control.defer()
    agent.sync()
    parent.call(endpoint, "POST", {"id": str(uuid4())}, status=409)
    with closing(sqlite3.connect(lab.environment["MMT_SERVER_DB"])) as connection, connection:
        assert (
            connection.execute("SELECT COUNT(*) FROM control_audit").fetchone()[0] >= 8
        )
    print(
        "PASS policy sync, command expiry, local relief advertised to parent and audit rows",
        flush=True,
    )
    print(
        "0.4 HTTP checks passed (6 groups; no native Windows action was executed).",
        flush=True,
    )


def main():
    with tempfile.TemporaryDirectory(prefix="mmt-v04-") as directory:
        lab = Lab(directory)
        try:
            run(lab)
            return 0
        except Exception as error:
            print(f"FAIL: {error}", file=sys.stderr)
            return 1
        finally:
            lab.close()


if __name__ == "__main__":
    raise SystemExit(main())
