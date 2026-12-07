"""Real HTTP family workflow tests; Windows input/actions are injected fixtures."""

from datetime import date, timedelta
from pathlib import Path
from contextlib import closing
import sqlite3
import sys
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent.apps import AppTracker
from agent.core import Agent
from agent.enforcement import Enforcer
from shared.common import today
from tests.integration.pairing import Client, Lab
from tests.integration.enforcement import FakeActivity, FakeNotice
from tests.integration.apps import FakeApps, APP_ID


def run(lab):
    lab.start("server")
    p = lab.parent
    p.csrf = p.call("/api/setup", "POST", {"password": "family-test-password"})["csrf"]
    code = p.pair_code("Family Windows fixture")["code"]
    agent = Agent(lab.directory / "family-agent.db", p.url, "windows", FakeActivity())
    agent.apps = AppTracker(agent, FakeApps())
    agent.enforcer = Enforcer(agent, FakeNotice(), lambda: None)
    agent.pair(code, True)
    for _ in range(4):
        agent.tick()
    agent.sync()
    with agent.db.connect() as c:
        identity = agent.get(c, "identity")
    device, token = identity["device_id"], identity["access_token"]
    base = f"/api/parent/devices/{device}"
    family = {
        "child_name": "An <fixture>",
        "age_band": "9-11",
        "group_limits": {"game": 0},
    }
    stranger = Client(p.url)
    stranger.call(base + "/family", "PUT", family, status=401)
    p.call(
        base + "/family", "PUT", family, status=403, headers={"X-CSRF-Token": "wrong"}
    )
    p.call(
        base + "/family", "PUT", {**family, "group_limits": {"game": True}}, status=422
    )
    p.call(base + "/family", "PUT", family)
    p.call(
        base + f"/apps/{APP_ID}",
        "PUT",
        {"label": "Fixture game", "category": "game", "enabled": False},
    )
    agent.sync()
    assert agent.apps.snapshot()["items"][0]["restriction"]
    p.call(base + "/preset", "POST", {"age_band": "6-8"})
    agent.sync()
    assert agent.snapshot()["daily_seconds"] == 75 * 60
    assert agent.snapshot()["family_policy"]["child_name"] == "An <fixture>"
    print(
        "PASS family auth/CSRF/validation, category quota, preset and child-name preservation",
        flush=True,
    )

    p.call(
        base + f"/apps/{APP_ID}",
        "PUT",
        {"label": "Fixture game", "category": "game", "enabled": True, "blocked": True},
    )
    agent.sync()
    agent.enforcer.step()
    assert agent.enforcer.pending["kind"] == "app"
    rid = agent.add_request(10, "Con xin mở app làm bài", "app", APP_ID)
    agent.sync()
    assert not agent.error, agent.error
    parent_row = next(
        r for r in p.call("/api/parent/overview")["requests"] if r["id"] == rid
    )
    assert parent_row["kind"] == "app" and parent_row["app_id"] == APP_ID
    p.call(f"/api/parent/requests/{rid}/decision", "POST", {"approved": True})
    agent.sync()
    first = agent.apps.snapshot()["items"][0]
    assert first["granted"] and first["restriction"] is None
    with agent.db.connect() as c:
        until = agent.get(c, "policy")["app_grants"][0]["until"]
    p.call(f"/api/parent/requests/{rid}/decision", "POST", {"approved": True})
    agent.sync()
    agent.enforcer.step()
    assert agent.enforcer.pending is None and not agent.apps.provider.closed
    with agent.db.connect() as c:
        assert agent.get(c, "policy")["app_grants"][0]["until"] == until
    assert agent.snapshot()["bonus_seconds"] == 0
    bad = {
        "id": str(uuid4()),
        "day": today(),
        "minutes": 10,
        "reason": "Unknown app",
        "kind": "app",
        "app_id": "b" * 64,
    }
    p.call("/api/agent/requests", "POST", bad, token=token, status=409)
    p.call("/api/agent/requests", "POST", {**bad, "id": rid}, token=token, status=409)
    print(
        "PASS app request roundtrip, isolated identity, one-time approval and cancellation of pending app closure",
        flush=True,
    )

    endpoint = base + "/exceptions"
    action = {"id": str(uuid4()), "action": "break"}
    stranger.call(endpoint, "POST", action, status=401)
    p.call(
        endpoint, "POST", action, headers={"Origin": "https://evil.test"}, status=403
    )
    first = p.call(endpoint, "POST", action)
    assert p.call(endpoint, "POST", action) == first
    p.call(endpoint, "POST", {**action, "action": "suspend"}, status=409)
    agent.sync()
    previous = agent.snapshot()["used_seconds"]
    for _ in range(5):
        agent.tick()
    assert (
        agent.snapshot()["used_seconds"] == previous
        and agent.activity_state == "parent_break"
    )
    p.call(endpoint, "POST", {"id": str(uuid4()), "action": "resume"})
    assert (
        p.call(endpoint, "POST", action) == {}
    )  # A delayed retry must not reapply an old break.
    p.call(endpoint, "POST", {"id": str(uuid4()), "action": "suspend"})
    agent.sync()
    agent.tick()
    agent.tick()
    assert (
        agent.snapshot()["quota_suspended"]
        and agent.snapshot()["used_seconds"] > previous
    )
    print(
        "PASS temporary exception auth, idempotency, pause/resume measurement and quota suspension",
        flush=True,
    )

    agent.acknowledge(True)
    agent.sync()
    state = p.call("/api/parent/overview")["devices"][0]
    assert (
        state["transparency"]["acknowledged"]
        and state["transparency"]["version"] == "0.6"
    )
    agent.acknowledge(False)
    agent.sync()
    assert not p.call("/api/parent/overview")["devices"][0]["transparency"][
        "acknowledged"
    ]
    assert len(agent.snapshot()["week"]) == 7
    assert agent.snapshot()["week"][-1]["seconds"] == agent.snapshot()["used_seconds"]
    print(
        "PASS editable transparency acknowledgement and child weekly report from stored usage",
        flush=True,
    )

    stranger.call("/api/parent/audit", status=401)
    p.call("/api/parent/audit?limit=101", status=422)
    p.call("/api/parent/audit?offset=-1", status=422)
    a = p.call("/api/parent/audit?limit=2")
    b = p.call("/api/parent/audit?limit=2&offset=2")
    assert len(a["items"]) == len(b["items"]) == 2
    assert not {r["id"] for r in a["items"]} & {r["id"] for r in b["items"]}
    assert a["total"] == b["total"] and a["total"] > 10
    events = p.call("/api/parent/audit?limit=100")["items"]
    assert {
        "account_setup",
        "paired",
        "family_policy",
        "request_approved",
        "transparency",
    } <= {r["action"] for r in events}
    assert token not in str(events) and "family-test-password" not in str(events)
    filtered = p.call(f"/api/parent/audit?device_id={device}&limit=100")["items"]
    assert all(r["device_id"] == device for r in filtered)
    print(
        "PASS authenticated audit pagination/filtering; no password or device token in events",
        flush=True,
    )

    old = (date.fromisoformat(today()) - timedelta(days=90)).isoformat()
    p.call(
        "/api/agent/heartbeat",
        "POST",
        {"usage": [{"day": old, "seconds": 1}]},
        token=token,
        status=422,
    )
    with closing(sqlite3.connect(lab.environment["MMT_SERVER_DB"])) as c, c:
        c.execute("INSERT INTO usage VALUES(?,?,?)", (device, old, 99))
    lab.stop("server")
    lab.start("server")
    agent.sync()
    assert not agent.error, agent.error
    with closing(sqlite3.connect(lab.environment["MMT_SERVER_DB"])) as c, c:
        assert (
            c.execute("SELECT COUNT(*) FROM usage WHERE day=?", (old,)).fetchone()[0]
            == 0
        )
    assert (
        p.call("/api/parent/overview")["devices"][0]["family_policy"]["child_name"]
        == "An <fixture>"
    )
    print(
        "PASS 90-calendar-day boundary, startup cleanup and preserved policy/identity after server restart",
        flush=True,
    )

    # Exercise local child API input/CSRF, including acknowledgement persistence.
    lab.start("agent")
    child = lab.child
    child.csrf = child.call("/api/state")["csrf"]
    child.call(
        "/api/transparency",
        "POST",
        {"acknowledged": True},
        headers={"X-CSRF-Token": "wrong"},
        status=403,
    )
    child.call("/api/transparency", "POST", {"acknowledged": "true"}, status=422)
    child.call("/api/transparency", "POST", {"acknowledged": True})
    assert child.call("/api/state")["transparency"]["acknowledged"]
    child.call(
        "/api/requests",
        "POST",
        {"kind": "app", "minutes": 5, "reason": "Missing app"},
        status=422,
    )
    print(
        "PASS real local child API validates acknowledgement and app request with CSRF",
        flush=True,
    )
    print(
        "0.6 family checks passed (7 groups; Windows actions are fixtures).", flush=True
    )


def main():
    with tempfile.TemporaryDirectory(prefix="mmt-family-") as directory:
        lab = Lab(directory)
        try:
            run(lab)
            return 0
        except Exception as error:
            print(f"FAIL: {type(error).__name__}: {error}", file=sys.stderr)
            for name in ("server", "agent"):
                path = lab.directory / f"{name}.log"
                if path.exists():
                    print(path.read_text(errors="replace")[-3000:], file=sys.stderr)
            return 1
        finally:
            lab.close()


if __name__ == "__main__":
    raise SystemExit(main())
