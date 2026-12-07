"""Monotonic server-time anchor; never grant a fresh day after wall-clock rollback."""
from datetime import datetime
import time
from shared.common import VIETNAM


class TrustedClock:
    def __init__(self, anchor=None):
        self.anchor = anchor or {}

    def now(self, wall=None, mono=None):
        wall = time.time() if wall is None else wall
        mono = time.monotonic() if mono is None else mono
        if not self.anchor:
            return wall
        previous = self.anchor['mono']
        if mono < previous:  # Reboot or new monotonic epoch: require server resync.
            return self.anchor['server']
        return self.anchor['server'] + mono - previous

    def day(self, wall=None, mono=None):
        return datetime.fromtimestamp(self.now(wall, mono), VIETNAM).date().isoformat()

    def suspect(self, wall=None, mono=None, tolerance=30):
        wall = time.time() if wall is None else wall
        mono = time.monotonic() if mono is None else mono
        return bool(self.anchor and (mono < self.anchor['mono'] or wall + tolerance < self.now(wall, mono)))

    def update(self, server_time, wall=None, mono=None):
        wall = time.time() if wall is None else wall
        mono = time.monotonic() if mono is None else mono
        server = datetime.fromisoformat(str(server_time).replace('Z', '+00:00')).timestamp()
        previous = self.now(wall, mono) if self.anchor else server
        self.anchor = {'server': max(server, previous), 'mono': mono}
        return self.anchor
