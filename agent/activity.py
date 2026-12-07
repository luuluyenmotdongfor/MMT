"""Activity samples and a conservative interval counter, independent of Windows APIs."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ActivitySample:
    state: str
    idle_seconds: float | None = None
    uptime_seconds: float | None = None
    awake_seconds: float | None = None
    error: str = ""


class ActivityClock:
    """Only charge short intervals whose two endpoints are active on the same day.

    An unknown interval (restart, sleep, blocked sampler, day boundary, API error)
    is discarded, rather than guessed. Sampling every second gives an approximate
    active-session measurement, not a record of keystrokes or application usage.
    """
    def __init__(self):
        self.previous = None
        self.day = None

    def advance(self, sample, day):
        previous, previous_day = self.previous, self.day
        self.previous, self.day = sample, day
        if previous is None or previous_day != day:
            return 0.0, sample.state
        if sample.state != "active" or previous.state != "active":
            return 0.0, sample.state
        if any(value is None for value in (sample.awake_seconds, previous.awake_seconds,
                                          sample.uptime_seconds, previous.uptime_seconds)):
            return 0.0, "sensor_error"
        awake = sample.awake_seconds - previous.awake_seconds
        elapsed = sample.uptime_seconds - previous.uptime_seconds
        # GetTickCount64 includes suspend; QueryUnbiasedInterruptTime excludes it.
        if elapsed > 3 or awake > 3 or elapsed - awake > 0.25:
            return 0.0, "resuming"
        if awake < 0 or elapsed < 0 or awake > elapsed + 0.25:
            return 0.0, "sensor_error"
        return min(awake, elapsed), "active"
