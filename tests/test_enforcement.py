"""No real locking: native action, desktop display and clocks are injected fakes."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from agent.core import Agent
from agent.enforcement import Enforcer
from shared.common import today


class Notice:
    ready = True
    error = "desktop fixture unavailable"
    acknowledge = True
    shown = ""
    events = []

    def send(self, payload):
        self.shown = payload.get("id", "") if self.acknowledge else ""

    def acknowledged(self, notice_id):
        return self.ready and self.shown == notice_id

    def poll_events(self):
        events, self.events = self.events, []
        return events


class EnforcementTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.wall, self.mono = 1_800_000_000.0, 100.0
        for name, value in (("time", lambda: self.wall), ("monotonic", lambda: self.mono)):
            patcher = patch("agent.enforcement.time."+name, side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.agent = Agent(Path(self.directory.name)/"agent.sqlite3", "http://127.0.0.1:1", mode="windows", activity=object())
        self.notice, self.calls = Notice(), 0
        self.agent.enforcer = Enforcer(self.agent, self.notice, self.action)
        self.control = self.agent.enforcer
        self.agent.activity_state = "active"
        self.agent.last_sync = self.wall
        with self.agent.db.connect(write=True) as connection:
            self.agent.put(connection, "identity", {"device_id": "fixture", "name": "fixture"})
            self.agent.put(connection, "policy", {"day": today(), "daily_seconds": 60, "lock_on_limit": False})

    def action(self):
        self.calls += 1

    def advance(self, seconds=1, online=True):
        for _ in range(seconds):
            self.wall += 1
            self.mono += 1
            if online:
                self.agent.last_sync = self.wall
            self.control.step()

    def command(self, status="queued", command_id=None, expires=None):
        row = {"id": command_id or str(uuid4()), "status": status,
               "expires": self.wall+120 if expires is None else expires}
        self.control.receive([row])
        return row

    def status(self, command_id):
        with self.agent.db.connect() as connection:
            return connection.execute("SELECT status FROM local_commands WHERE id=?", (command_id,)).fetchone()[0]

    def quota(self, enabled=True):
        with self.agent.db.connect(write=True) as connection:
            self.agent.put(connection, "policy", {"day": today(), "daily_seconds": 60, "lock_on_limit": enabled})
            connection.execute("INSERT OR REPLACE INTO usage VALUES(?,?)", (today(), 60))

    def test_default_quota_locking_is_off(self):
        self.quota(False)
        self.advance(65)
        self.assertIsNone(self.control.pending)
        self.assertEqual(self.calls, 0)

    def test_quota_warning_10_5_1_and_60_second_grace(self):
        seen=[]
        original=self.notice.send
        def record(payload):
            if payload.get('id','').startswith('quota-warning-'):
                seen.append(payload['id'].rsplit('-',1)[-1])
            original(payload)
        self.notice.send=record
        with self.agent.db.connect(write=True) as c:
            self.agent.put(c,'policy',{'day':today(),'daily_seconds':700,'lock_on_limit':True})
        for used in (100,400,640,700):
            with self.agent.db.connect(write=True) as c:
                c.execute('INSERT OR REPLACE INTO usage VALUES(?,?)',(today(),used))
            self.advance(1)
        self.assertEqual(seen,['600','300','60'])
        self.advance(59)
        self.assertEqual(self.calls,0)
        self.advance(2)
        self.assertEqual(self.calls,1)

    def test_schedule_exclusion_locks_within_five_seconds(self):
        with self.agent.db.connect(write=True) as c:
            self.agent.put(c,'policy',{'day':today(),'daily_seconds':7200,
                'schedule_policy':{'enabled':True,'matrix':['0'*48]*7}})
        self.advance(5)
        self.assertEqual(self.calls,1)

    def test_urgent_lock_bypasses_thirty_second_warning(self):
        command={'id':str(uuid4()),'action':'lock'}
        self.assertTrue(self.control.urgent(command))
        self.assertEqual(self.calls,1)
        self.assertEqual(self.status(command['id']),'requested')
        self.assertTrue(self.control.urgent(command))
        self.assertEqual(self.calls,1)
        self.agent.activity_state = "locked"
        self.advance()
        self.assertEqual(self.status(command['id']), 'locked')

    def test_short_quota_only_warns_at_one_minute(self):
        state = dict(paired=True, lock_on_limit=True, day=today())
        with patch.object(self.notice, 'send') as send:
            for seconds in (180, 179, 61, 60, 59):
                self.control.quota_warning(dict(state, remaining_seconds=seconds), self.mono)
        self.assertEqual([c.args[0]['title'] for c in send.call_args_list], ['Còn 1 phút dùng máy'])

    def test_visible_full_countdown_then_native_request_then_confirmation(self):
        command = self.command()
        self.control.step()
        self.assertEqual(self.status(command["id"]), "warning")
        self.advance(30)
        self.assertEqual(self.calls, 0)
        self.advance()
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.status(command["id"]), "requested")
        self.agent.activity_state = "locked"
        self.advance()
        self.assertEqual(self.status(command["id"]), "locked")
        self.control.receive([command])
        self.agent.activity_state = "active"
        self.advance(40)
        self.assertEqual(self.calls, 1)

    def test_hidden_or_unacknowledged_notice_never_locks(self):
        self.notice.acknowledge = False
        command = self.command()
        self.advance(10)
        self.assertEqual(self.status(command["id"]), "failed")
        self.assertEqual(self.calls, 0)

    def test_notice_failure_mid_countdown_fails_without_lock(self):
        command = self.command()
        self.advance(10)
        self.notice.ready = False
        self.advance()
        self.assertEqual(self.status(command["id"]), "failed")
        self.assertEqual(self.calls, 0)

    def test_remote_cancellation_prevents_action(self):
        command = self.command()
        self.advance(10)
        self.control.receive([{**command, "status": "cancel_requested"}])
        self.advance(40)
        self.assertEqual(self.status(command["id"]), "cancelled")
        self.assertEqual(self.calls, 0)

    def test_cancel_before_delivery_has_durable_receipt(self):
        command = self.command("cancel_requested")
        self.assertEqual(self.status(command["id"]), "cancelled")
        self.assertEqual(self.control.results()[0]["id"], command["id"])

    def test_remote_connection_loss_cancels_countdown(self):
        command = self.command()
        self.agent.last_sync = self.wall-200  # More than two 60s heartbeats lost.
        self.advance(1, online=False)
        self.assertEqual(self.status(command["id"]), "cancelled")
        self.assertEqual(self.calls, 0)

    def test_approved_bonus_cancels_quota_warning(self):
        self.quota()
        self.advance(10)
        command_id = self.control.pending["id"]
        with self.agent.db.connect(write=True) as connection:
            self.agent.put(connection, "policy", {"day": today(), "daily_seconds": 60, "bonus_seconds": 300, "lock_on_limit": True})
        self.advance(30)
        self.assertEqual(self.status(command_id), "cancelled")
        self.assertEqual(self.calls, 0)

    def test_disabling_policy_cancels_quota_warning(self):
        self.quota()
        self.advance(10)
        command_id = self.control.pending["id"]
        self.quota(False)
        self.advance(30)
        self.assertEqual(self.status(command_id), "cancelled")
        self.assertEqual(self.calls, 0)

    def test_cached_quota_works_offline_and_cooldown_prevents_repeated_lock(self):
        self.quota()
        self.advance(62, online=False)  # 60s grace after quota is exhausted.
        self.assertEqual(self.calls, 1)
        self.agent.activity_state = "locked"
        self.advance(online=False)
        self.agent.activity_state = "active"
        self.advance(60, online=False)
        self.assertEqual(self.calls, 1)
        self.assertIsNone(self.control.pending)

    def test_local_relief_cancels_and_blocks_new_commands_for_ten_minutes(self):
        command = self.command()
        self.advance(10)
        self.notice.events = [{"event": "pause", "id": command["id"]}]
        self.advance()
        self.assertEqual(self.status(command["id"]), "cancelled")
        self.assertGreater(self.control.pause_until, self.wall+590)
        self.assertFalse(self.control.view()["ready"])
        new = self.command()
        self.advance()
        self.assertEqual(self.status(new["id"]), "cancelled")
        self.quota()
        self.advance(60)
        self.assertEqual(self.calls, 0)

    def test_sleep_or_stalled_loop_does_not_instantly_lock_on_resume(self):
        command = self.command()
        self.advance(10)
        self.wall += 45
        self.mono += 45
        self.agent.last_sync = self.wall
        self.control.step()
        self.assertEqual(self.status(command["id"]), "cancelled")
        self.assertEqual(self.calls, 0)

    def test_unknown_session_never_locks(self):
        command = self.command()
        self.advance(10)
        self.agent.activity_state = "sensor_error"
        self.advance()
        self.assertEqual(self.status(command["id"]), "cancelled")
        self.assertEqual(self.calls, 0)

    def test_already_locked_session_is_not_locked_again(self):
        command = self.command()
        self.advance(10)
        self.agent.activity_state = "locked"
        self.advance()
        self.assertEqual(self.status(command["id"]), "cancelled")
        self.assertEqual(self.calls, 0)

    def test_native_failure_is_visible_and_not_retried(self):
        def fail():
            self.calls += 1
            raise OSError("fixture native failure")
        self.control.lock_action = fail
        command = self.command()
        self.advance(45)
        self.assertEqual(self.status(command["id"]), "failed")
        self.assertEqual(self.calls, 1)

    def test_native_return_value_is_not_claimed_as_success(self):
        command = self.command()
        self.advance(45)
        self.assertEqual(self.status(command["id"]), "unconfirmed")
        self.assertEqual(self.calls, 1)

    def test_restart_after_attempt_never_replays_native_action(self):
        command = self.command()
        self.advance(32)
        self.assertEqual(self.status(command["id"]), "requested")
        self.agent.enforcer = self.control = Enforcer(self.agent, self.notice, self.action)
        self.control.receive([command])
        self.advance(45)
        self.assertEqual(self.status(command["id"]), "unconfirmed")
        self.assertEqual(self.calls, 1)

    def test_restart_during_warning_cancels_old_command(self):
        command = self.command()
        self.advance(10)
        self.agent.enforcer = self.control = Enforcer(self.agent, self.notice, self.action)
        self.control.receive([command])
        self.advance(45)
        self.assertEqual(self.status(command["id"]), "cancelled")
        self.assertEqual(self.calls, 0)

    def test_expired_command_is_never_executed(self):
        command = self.command(expires=self.wall-1)
        self.advance(35)
        self.assertEqual(self.status(command["id"]), "expired")
        self.assertEqual(self.calls, 0)

    def test_server_receipt_acknowledgement_clears_outbox(self):
        command = self.command()
        self.advance()
        self.assertEqual(len(self.control.results()), 1)
        self.control.receive([{**command, "status": "warning"}])
        self.assertEqual(self.control.results(), [])
        self.control.defer()
        self.assertEqual(self.control.results()[0]["status"], "cancelled")

    def test_expiry_cancel_race_does_not_leave_receipt_stuck_forever(self):
        command = self.command()
        self.advance()
        self.control.defer()
        self.assertEqual(self.control.results()[0]["status"], "cancelled")
        self.control.receive([{**command, "status": "expired"}])
        self.assertEqual(self.control.results(), [])


if __name__ == "__main__":
    unittest.main()
