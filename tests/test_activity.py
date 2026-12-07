"""Deterministic activity tests. These do NOT execute native Windows APIs on Linux."""

import ctypes as C
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from agent.activity import ActivityClock, ActivitySample
from agent.core import Agent, AgentError
from agent.windows_activity import (
    DWORD,
    LASTINPUTINFO,
    WTSINFOEXW,
    WTSINFOEX_LEVEL1_W,
    WindowsActivity,
    idle_duration,
    session_state,
)
from shared.common import today


def sample(time, state="active", awake=None):
    return ActivitySample(
        state, 0 if state == "active" else None, time, time if awake is None else awake
    )


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.clock = ActivityClock()

    def test_only_active_to_active_intervals_count(self):
        states = [
            (sample(0), 0),
            (sample(1), 1),
            (sample(2, "idle"), 0),
            (sample(60, "idle"), 0),
            (sample(61), 0),
            (sample(62), 1),
        ]
        for point, expected in states:
            self.assertEqual(self.clock.advance(point, "2026-11-03")[0], expected)

    def test_lock_disconnect_and_errors_stop_counting(self):
        for state in ("locked", "disconnected", "sensor_error", "unsupported"):
            clock = ActivityClock()
            clock.advance(sample(0), "day")
            self.assertEqual(clock.advance(sample(1, state), "day")[0], 0)
            self.assertEqual(clock.advance(sample(100), "day")[0], 0)
            self.assertEqual(clock.advance(sample(101), "day")[0], 1)

    def test_sleep_gap_and_stalled_sampler_are_discarded(self):
        self.clock.advance(sample(100, awake=100), "day")
        self.assertEqual(
            self.clock.advance(sample(3700, awake=101), "day"), (0, "resuming")
        )
        self.assertEqual(
            self.clock.advance(sample(3701, awake=102), "day"), (1, "active")
        )
        self.assertEqual(
            self.clock.advance(sample(3710, awake=111), "day"), (0, "resuming")
        )

    def test_short_suspend_is_not_charged(self):
        self.clock.advance(sample(0, awake=0), "day")
        self.assertEqual(
            self.clock.advance(sample(2, awake=0.1), "day"), (0, "resuming")
        )

    def test_calendar_change_resets_interval(self):
        self.clock.advance(sample(0), "2026-11-03")
        self.assertEqual(self.clock.advance(sample(1), "2026-11-04")[0], 0)
        self.assertEqual(self.clock.advance(sample(2), "2026-11-04")[0], 1)

    def test_invalid_clock_data_never_adds_usage(self):
        self.clock.advance(sample(5), "day")
        self.assertEqual(self.clock.advance(sample(4), "day"), (0, "sensor_error"))
        self.assertEqual(
            self.clock.advance(ActivitySample("active"), "day"), (0, "sensor_error")
        )


class BindingTests(unittest.TestCase):
    def make_sampler(self):
        probe = WindowsActivity.__new__(WindowsActivity)
        probe.supported = True
        probe.initialization_error = ""
        probe.idle_threshold = 60
        probe._session = lambda: "active"

        class Kernel:
            uptime = 61_000

            def GetTickCount64(self):
                return self.uptime

            def QueryUnbiasedInterruptTime(self, pointer):
                C.cast(pointer, C.POINTER(C.c_uint64))[0] = 600_000_000
                return 1

        class User:
            def GetLastInputInfo(self, pointer):
                C.cast(pointer, C.POINTER(LASTINPUTINFO)).contents.dwTime = 1000
                return 1

        probe.kernel, probe.user = Kernel(), User()
        return probe

    def test_idle_threshold_is_applied_to_native_tick_values(self):
        probe = self.make_sampler()
        self.assertEqual(probe.sample().state, "idle")
        probe.kernel.uptime = 60_999
        self.assertEqual(probe.sample().state, "active")
        self.assertAlmostEqual(probe.sample().idle_seconds, 59.999)

    def test_locked_desktop_does_not_require_reading_user_input(self):
        probe = self.make_sampler()
        probe._session = lambda: "locked"
        probe.user = None
        self.assertEqual(probe.sample().state, "locked")

    def test_failed_native_call_is_not_reported_as_active(self):
        probe = self.make_sampler()
        probe.user.GetLastInputInfo = lambda _: 0
        with patch(
            "agent.windows_activity.C.get_last_error", return_value=5, create=True
        ):
            result = probe.sample()
        self.assertEqual(result.state, "sensor_error")
        self.assertIn("GetLastInputInfo", result.error)

    def test_windows_sdk_layout(self):
        self.assertEqual(C.sizeof(LASTINPUTINFO), 8)
        self.assertEqual(C.sizeof(WTSINFOEX_LEVEL1_W), 224)
        self.assertEqual(C.sizeof(WTSINFOEXW), 232)
        self.assertEqual(WTSINFOEXW.Data.offset, 8)
        self.assertEqual(WTSINFOEX_LEVEL1_W.SessionFlags.offset, 8)

    def test_input_tick_wrap(self):
        self.assertEqual(idle_duration(0x100000000 + 500, 0xFFFFFFFF - 499), 1.0)
        self.assertEqual(idle_duration(61_000, 1000), 60.0)

    def test_lock_flags_and_connection_state(self):
        self.assertEqual(session_state(0, 0), "locked")
        self.assertEqual(session_state(0, 1), "active")
        self.assertEqual(session_state(4, 1), "disconnected")
        self.assertEqual(session_state(0, -1), "sensor_error")

    def test_session_buffer_is_freed_on_success_and_invalid_buffer(self):
        info = WTSINFOEXW()
        info.Level = 1
        info.Data.WTSInfoExLevel1.SessionId = 7
        info.Data.WTSInfoExLevel1.SessionState = 0
        info.Data.WTSInfoExLevel1.SessionFlags = 0

        class FakeWTS:
            length = C.sizeof(info)
            freed = 0

            def WTSQuerySessionInformationW(
                self, server, session, kind, buffer, length
            ):
                assert (session, kind) == (7, 25)
                C.cast(buffer, C.POINTER(C.c_void_p))[0] = C.cast(
                    C.pointer(info), C.c_void_p
                )
                C.cast(length, C.POINTER(DWORD))[0] = self.length
                return 1

            def WTSFreeMemory(self, buffer):
                self.freed += 1

        probe = WindowsActivity.__new__(WindowsActivity)
        probe.session_id = 7
        probe.wts = FakeWTS()
        self.assertEqual(probe._session(), "locked")
        self.assertEqual(probe.wts.freed, 1)
        probe.wts.length = 4
        with self.assertRaises(OSError):
            probe._session()
        self.assertEqual(probe.wts.freed, 2)

    @unittest.skipIf(
        sys.platform == "win32", "This assertion is for unsupported platforms"
    )
    def test_linux_does_not_silently_simulate_windows(self):
        self.assertEqual(WindowsActivity().sample().state, "unsupported")


class FakeActivity:
    value = sample(0)

    def sample(self):
        return self.value


class WindowsCounterTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "windows.sqlite3"
        self.probe = FakeActivity()
        self.agent = Agent(
            self.path, "http://127.0.0.1:1", mode="windows", activity=self.probe
        )
        with self.agent.db.connect(write=True) as connection:
            self.agent.put(
                connection,
                "identity",
                {"device_id": "fixture", "name": "Windows fixture"},
            )
            self.agent.put(
                connection,
                "policy",
                {"day": today(), "daily_seconds": 60, "bonus_seconds": 0},
            )

    def tick(self, value):
        self.probe.value = value
        self.agent.tick()

    def test_real_usage_keeps_counting_past_quota(self):
        with self.agent.db.connect(write=True) as connection:
            connection.execute("INSERT INTO usage VALUES(?,?)", (today(), 59))
        self.tick(sample(0))
        self.tick(sample(2))
        state = self.agent.snapshot()
        self.assertEqual(state["used_seconds"], 61)
        self.assertEqual(state["remaining_seconds"], 0)
        self.assertTrue(state["active"])
        with self.assertRaises(AgentError):
            self.agent.set_active(False)

    def test_status_history_and_no_time_added_while_locked(self):
        for value in (
            sample(0),
            sample(2),
            sample(3, "locked"),
            sample(40, "locked"),
            sample(41),
            sample(42),
        ):
            self.tick(value)
        state = self.agent.snapshot()
        self.assertEqual(state["used_seconds"], 3)
        self.assertEqual(
            [r["state"] for r in state["activity_events"]],
            ["active", "locked", "active"],
        )

    def test_restart_does_not_charge_time_while_agent_was_stopped(self):
        self.tick(sample(0))
        self.tick(sample(2))
        restarted = Agent(
            self.path, "http://127.0.0.1:1", mode="windows", activity=self.probe
        )
        self.probe.value = sample(500)
        restarted.tick()
        self.assertEqual(restarted.snapshot()["used_seconds"], 2)
        self.probe.value = sample(501)
        restarted.tick()
        self.assertEqual(restarted.snapshot()["used_seconds"], 3)

    def test_mode_switch_cannot_relabel_existing_usage(self):
        with self.assertRaises(AgentError):
            Agent(self.path, "http://127.0.0.1:1", mode="demo")

    def test_unpaired_agent_does_not_count(self):
        with self.agent.db.connect(write=True) as connection:
            connection.execute("DELETE FROM settings WHERE key='identity'")
        self.tick(sample(0))
        self.tick(sample(2))
        state = self.agent.snapshot()
        self.assertEqual(state["activity_state"], "awaiting_pair")
        self.assertEqual(state["used_seconds"], 0)


if __name__ == "__main__":
    unittest.main()
