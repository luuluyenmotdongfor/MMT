"""Counter invariants that are hard to exercise by waiting in a browser."""

from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent.core import Agent, AgentError
from shared.common import today


class CounterTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "agent.sqlite3"
        self.agent = Agent(self.path, "http://127.0.0.1:1")
        with self.agent.db.connect(write=True) as connection:
            self.agent.put(
                connection, "identity", {"device_id": "fixture", "name": "Test"}
            )
            self.agent.put(
                connection,
                "policy",
                {"day": today(), "daily_seconds": 60, "bonus_seconds": 0},
            )

    def test_stops_at_quota(self):
        self.agent.set_active(True)
        for _ in range(35):
            self.agent.tick(self.agent.last_tick + 2)
        state = self.agent.snapshot()
        self.assertEqual(state["used_seconds"], 60)
        self.assertEqual(state["remaining_seconds"], 0)
        self.assertFalse(state["active"])

    def test_pause_and_suspend_do_not_add_time(self):
        self.agent.tick(self.agent.last_tick + 2)
        self.assertEqual(self.agent.snapshot()["used_seconds"], 0)
        self.agent.set_active(True)
        self.agent.tick(self.agent.last_tick + 3600)
        self.assertEqual(self.agent.snapshot()["used_seconds"], 0)
        self.agent.tick(self.agent.last_tick + 2)
        self.assertEqual(self.agent.snapshot()["used_seconds"], 2)

    def test_day_rollover_discards_yesterdays_bonus_and_usage(self):
        old_day = today()
        new_day = (date.fromisoformat(old_day) + timedelta(days=1)).isoformat()
        with self.agent.db.connect(write=True) as connection:
            self.agent.put(
                connection,
                "policy",
                {"day": old_day, "daily_seconds": 60, "bonus_seconds": 1200},
            )
            connection.execute("INSERT INTO usage VALUES(?,?)", (old_day, 40))
        self.agent.set_active(True)
        with patch("agent.core.today", return_value=new_day):
            self.agent.tick(self.agent.last_tick + 2)
            self.agent.tick(self.agent.last_tick + 2)
            state = self.agent.snapshot()
            self.assertEqual(state["bonus_seconds"], 0)
            self.assertEqual(state["used_seconds"], 2)
            self.assertEqual(state["remaining_seconds"], 58)

    def test_counter_survives_restart_without_resetting_usage(self):
        self.agent.set_active(True)
        self.agent.tick(self.agent.last_tick + 2)
        restarted = Agent(self.path, "http://127.0.0.1:1")
        self.assertEqual(restarted.snapshot()["used_seconds"], 2)
        self.assertFalse(restarted.snapshot()["active"])

    def test_usage_and_request_remain_after_failed_sync(self):
        self.agent.set_active(True)
        self.agent.tick(self.agent.last_tick + 2)
        self.agent.add_request(5, "Finish homework")
        self.agent.sync()
        state = self.agent.snapshot()
        self.assertEqual(state["used_seconds"], 2)
        self.assertEqual(state["requests"][0]["status"], "queued")
        self.assertTrue(state["error"])

    def test_rejected_outbox_does_not_block_policy_updates(self):
        self.agent.add_request(5, "Finish homework")
        import time
        from shared.crypto import b64
        from shared.policy import sign_policy

        key = b64(b"k" * 32)
        with self.agent.db.connect(write=True) as c:
            self.agent.put(
                c,
                "identity",
                {
                    "device_id": "fixture",
                    "access_token": "fixture",
                    "refresh_token": "fixture",
                    "access_expires_at": time.time() + 900,
                    "policy_key": key,
                },
            )

        def response(route, payload=None, token=None, method='POST'):
            if route.endswith('/erasure'):
                return {'generation':0}
            if route.endswith("/requests"):
                raise AgentError("Too many pending requests")
            return {
                "policy": sign_policy(
                    {
                        "id": "fixture",
                        "policy_id": "fixture:1",
                        "policy_version": 1,
                        "expires_at": time.time() + 259200,
                        "day": today(),
                        "daily_seconds": 120,
                        "bonus_seconds": 0,
                        "used_seconds": 0,
                    },
                    key,
                ),
                "requests": [],
            }

        with patch.object(self.agent, "http", side_effect=response):
            self.agent.sync()
        state = self.agent.snapshot()
        self.assertEqual(state["daily_seconds"], 120)
        self.assertTrue(state["online"])
        self.assertEqual(state["requests"][0]["status"], "queued")


if __name__ == "__main__":
    unittest.main()
