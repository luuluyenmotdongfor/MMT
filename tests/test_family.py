from datetime import datetime, timedelta
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from agent.apps import AppTracker
from agent.core import Agent, AgentError
from agent.enforcement import Enforcer
from shared.common import today, VIETNAM
from shared.family import (
    FamilyPolicy,
    RequestDetails,
    app_granted,
    break_until,
    quota_suspended,
)
from shared.retention import cleanup
from server.database import create_database
from tests.integration.enforcement import FakeActivity, FakeNotice
from test_apps import FakeApps, APP_ID


class FamilyRulesTests(unittest.TestCase):
    def test_group_limits_require_valid_category_and_strict_minutes(self):
        self.assertEqual(
            FamilyPolicy(group_limits={"game": 0}).group_limits, {"game": 0}
        )
        for limits in (
            {"game": True},
            {"game": "60"},
            {"game": -1},
            {"game": 1441},
            {"madeup": 5},
        ):
            with self.assertRaises(ValidationError):
                FamilyPolicy(group_limits=limits)

    def test_requests_require_app_identity_only_for_app_kind(self):
        for fields in (
            {"kind": "app"},
            {"kind": "time", "app_id": APP_ID},
            {"kind": "app", "app_id": "bad"},
        ):
            with self.assertRaises(ValidationError):
                RequestDetails(minutes=5, reason="Homework", **fields)

    def test_exceptions_and_grants_expire_without_server(self):
        now = time.time()
        p = {
            "day": today(),
            "exceptions": {"break_until": now + 1, "suspend_day": today()},
            "app_grants": [{"app_id": APP_ID, "day": today(), "until": now + 1}],
        }
        self.assertTrue(app_granted(p, APP_ID, now))
        self.assertFalse(app_granted(p, "b" * 64, now))
        self.assertFalse(app_granted(p, APP_ID, now + 2))
        self.assertEqual(break_until(p, now + 2), 0)
        tomorrow = (datetime.now(VIETNAM).date() + timedelta(days=1)).isoformat()
        with patch("shared.family.today", return_value=tomorrow):
            self.assertFalse(quota_suspended(p))
            self.assertFalse(app_granted(p, APP_ID, now))
            self.assertEqual(break_until(p, now), 0)


class FamilyAgentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "agent.db"
        self.agent = Agent(self.path, "http://127.0.0.1:1", "windows", FakeActivity())
        self.provider = FakeApps()
        self.agent.apps = self.apps = AppTracker(self.agent, self.provider)
        self.agent.enforcer = self.control = Enforcer(
            self.agent, FakeNotice(), lambda: None
        )
        self.policy = {
            "day": today(),
            "daily_seconds": 60,
            "lock_on_limit": True,
            "app_rules": [
                {
                    "app_id": APP_ID,
                    "label": "Game",
                    "category": "game",
                    "enabled": False,
                }
            ],
            "family_policy": {"group_limits": {"game": 1}},
        }
        with self.agent.db.connect(write=True) as c:
            self.agent.put(c, "identity", {"device_id": "fixture", "name": "Fixture"})
        self.save()
        self.apps.observe(0, "active")

    def save(self):
        with self.agent.db.connect(write=True) as c:
            self.agent.put(c, "policy", self.policy)

    def test_group_quota_combines_two_classified_apps(self):
        self.apps.observe(2, "active")
        second = "b" * 64
        self.provider.value["app_id"] = second
        self.apps.observe(0, "active")
        self.policy["app_rules"].append(
            {"app_id": second, "category": "game", "label": "Second", "enabled": False}
        )
        self.save()
        with self.agent.db.connect(write=True) as c:
            c.execute(
                "INSERT INTO application_usage VALUES(?,?,?)", (second, today(), 59)
            )
        state = self.apps.snapshot()
        self.assertEqual(state["groups"]["game"], 61)
        self.assertTrue(all(row["restriction"] for row in state["items"]))

    def test_protected_app_stays_protected_with_zero_group_quota(self):
        self.policy["family_policy"]["group_limits"]["game"] = 0
        self.save()
        self.provider.value["protected_reason"] = "Protected fixture"
        self.apps.observe(1, "active")
        self.assertIsNone(self.apps.snapshot()["items"][0]["restriction"])

    def test_grant_bypasses_app_block_but_not_total_machine_quota(self):
        self.policy["app_rules"][0].update(enabled=True, blocked=True)
        self.policy["app_grants"] = [
            {"app_id": APP_ID, "day": today(), "until": time.time() + 60}
        ]
        self.save()
        self.assertIsNone(self.apps.snapshot()["items"][0]["restriction"])
        with self.agent.db.connect(write=True) as c:
            c.execute("INSERT INTO usage VALUES(?,?)", (today(), 60))
        self.assertEqual(
            self.control.restriction(self.agent.snapshot()), {"kind": "quota"}
        )

    def test_grant_expiry_restores_app_restriction(self):
        self.policy["app_rules"][0].update(enabled=True, blocked=True)
        self.policy["app_grants"] = [
            {"app_id": APP_ID, "day": today(), "until": time.time() - 1}
        ]
        self.save()
        self.assertIsNotNone(self.apps.snapshot()["items"][0]["restriction"])

    def test_suspend_quotas_still_measures_and_keeps_app_block(self):
        self.policy["exceptions"] = {"suspend_day": today()}
        self.policy["app_rules"][0].update(enabled=True, blocked=False, daily_minutes=1)
        self.save()
        for _ in range(65):
            self.agent.tick()
        self.assertGreaterEqual(self.agent.snapshot()["used_seconds"], 60)
        self.assertIsNone(self.control.restriction(self.agent.snapshot()))
        self.policy["app_rules"][0]["blocked"] = True
        self.save()
        self.assertEqual(self.control.restriction(self.agent.snapshot())["kind"], "app")

    def test_break_does_not_count_or_resume_with_a_large_jump(self):
        self.agent.tick()
        self.agent.tick()
        old = self.agent.snapshot()["used_seconds"]
        self.policy["exceptions"] = {"break_until": time.time() + 900}
        self.save()
        for _ in range(10):
            self.agent.tick()
        self.assertEqual(self.agent.activity_state, "parent_break")
        self.assertEqual(self.agent.snapshot()["used_seconds"], old)
        self.assertIsNone(self.control.restriction(self.agent.snapshot()))
        self.policy["exceptions"] = {}
        self.save()
        self.agent.tick()
        self.agent.tick()
        self.assertEqual(self.agent.snapshot()["used_seconds"], old + 1)

    def test_app_request_and_acknowledgement_survive_restart(self):
        self.agent.add_request(10, "Please open game", "app", APP_ID)
        self.agent.acknowledge(True)
        new = Agent(self.path, "http://127.0.0.1:1", "windows", FakeActivity())
        self.assertEqual(new.snapshot()["requests"][0]["kind"], "app")
        self.assertTrue(new.snapshot()["transparency"]["acknowledged"])
        new.acknowledge(False)
        self.assertFalse(new.snapshot()["transparency"]["acknowledged"])

    def test_unknown_app_cannot_create_local_request(self):
        with self.assertRaises(AgentError):
            self.agent.add_request(10, "Unknown app", "app", "c" * 64)

    def test_child_week_is_derived_from_real_records(self):
        self.apps.observe(2, "active")
        self.agent.tick()
        self.agent.tick()
        state = self.agent.snapshot()
        self.assertEqual(len(state["week"]), 7)
        self.assertEqual(state["week"][-1]["seconds"], 1)
        self.assertEqual(state["applications"]["items"][0]["week_seconds"], 3)


class RetentionTests(unittest.TestCase):
    def test_server_keeps_exactly_90_days_and_preserves_identity_and_policy(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(os.environ, {"MMT_SERVER_DB": str(Path(directory) / "s.db")}),
        ):
            database = create_database()
            now = datetime.now(VIETNAM)
            keep = (now.date() - timedelta(days=89)).isoformat()
            old = (now.date() - timedelta(days=90)).isoformat()
            with database.connect(write=True) as c:
                c.execute(
                    "INSERT INTO users(id,username,role,password_hash,owner_id,created) VALUES('p','parent','parent','!fixture','p',0)"
                )
                c.execute("INSERT INTO children VALUES('c','p','Fixture','7-11',0)")
                c.execute(
                    "INSERT INTO devices(id,name,token_hash,created,owner_id,child_id) VALUES('id','Fixture','hash',0,'p','c')"
                )
                c.executemany("INSERT INTO usage VALUES('id',?,100)", [(keep,), (old,)])
                c.execute(
                    "INSERT INTO control_audit(device_id,action,detail,at) VALUES('id','test','old',0)"
                )
                c.execute(
                    "INSERT INTO audit_events(device_id,action,detail,at) VALUES('id','test','old',0)"
                )
                c.execute(
                    "INSERT INTO requests(id,device_id,day,minutes,reason,status,created) VALUES('old','id',?,5,'Test','pending',0)",
                    (old,),
                )
            cleanup(database, "server", now)
            with database.connect() as c:
                self.assertEqual(
                    [r[0] for r in c.execute("SELECT day FROM usage")], [keep]
                )
                self.assertEqual(
                    c.execute("SELECT token_hash FROM devices").fetchone()[0], "hash"
                )
                self.assertEqual(
                    c.execute("SELECT COUNT(*) FROM requests").fetchone()[0], 0
                )
                self.assertEqual(
                    c.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0], 0
                )

    def test_agent_retention_removes_old_usage_outbox_and_events(self):
        with tempfile.TemporaryDirectory() as directory:
            agent = Agent(Path(directory) / "a.db", "http://127.0.0.1:1")
            old = (datetime.now(VIETNAM).date() - timedelta(days=90)).isoformat()
            with agent.db.connect(write=True) as c:
                agent.put(c, "identity", {"device_id": "fixture"})
                agent.put(
                    c,
                    "policy",
                    {
                        "day": old,
                        "daily_seconds": 3600,
                        "used_seconds": 123,
                        "app_today": [],
                    },
                )
                c.execute("INSERT INTO usage VALUES(?,123)", (old,))
                c.execute(
                    "INSERT INTO outbox(id,day,minutes,reason,status,created) VALUES('old',?,5,'Test','queued',0)",
                    (old,),
                )
                c.execute("INSERT INTO activity_events(at,state) VALUES(0,'idle')")
            cleanup(agent.db, "agent")
            with agent.db.connect() as c:
                self.assertEqual(
                    c.execute("SELECT COUNT(*) FROM usage").fetchone()[0], 0
                )
                self.assertEqual(
                    c.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 0
                )
                self.assertEqual(
                    c.execute("SELECT COUNT(*) FROM activity_events").fetchone()[0], 0
                )
                self.assertEqual(agent.get(c, "identity")["device_id"], "fixture")
                self.assertNotIn("used_seconds", agent.get(c, "policy"))
                self.assertEqual(agent.get(c, "policy")["daily_seconds"], 3600)
