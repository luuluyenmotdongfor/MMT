"""Monotonic server-time anchor; never grant a fresh day after wall-clock rollback."""
from datetime import datetime
import time
import sys

from shared.common import VIETNAM


def boot_id():
    if sys.platform == 'win32':
        import ctypes
        # SystemBootEnvironmentInformation starts with the boot-session GUID.
        info = ctypes.create_string_buffer(32)
        query = ctypes.windll.ntdll.NtQuerySystemInformation
        if query(90, ctypes.byref(info), ctypes.sizeof(info), None) == 0:
            return info.raw[:16].hex()
    elif sys.platform.startswith('linux'):
        from pathlib import Path
        try:
            return Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        except OSError:
            pass
    return None


class TrustedClock:
    def __init__(self, anchor=None):
        self.anchor = anchor or {}
        self.boot = boot_id()

    def restore(self):
        if not self.anchor:
            return False
        mono, wall = time.monotonic(), time.time()
        old_boot = self.anchor.get('boot')
        legacy = 'wall' not in self.anchor or 'boot' not in self.anchor
        rebooted = mono < self.anchor['mono'] or (old_boot and self.boot and old_boot != self.boot)
        if not rebooted and not legacy:
            return False
        # Monotonic epochs cannot be subtracted across boots. Use the wall-time
        # delta only here, bounded below by uptime since the new boot.
        if legacy:
            # Old caches do not identify a boot. Count both the possible uptime
            # delta and wall elapsed time, then persist the migrated anchor once.
            elapsed = max(0, mono-self.anchor['mono'], wall-self.anchor['server'])
        else:
            elapsed = max(mono, wall-self.anchor['wall'])
        self.anchor = {'server': self.anchor['server'] + elapsed, 'mono': mono,
                       'wall': wall, 'boot': self.boot, 'estimated': True}
        return True

    def local_datetime(self):
        return datetime.fromtimestamp(self.now(), VIETNAM)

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
        # An offline boot estimate can inherit an incorrect wall clock. Replace
        # that estimate with authenticated server time on the next heartbeat.
        previous = self.now(wall, mono) if self.anchor and not self.anchor.get('estimated') else server
        self.anchor = {'server': max(server, previous), 'mono': mono, 'wall': wall, 'boot': self.boot}
        return self.anchor
