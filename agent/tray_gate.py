"""NT1 gate: a fresh session token and visible tray heartbeat are mandatory."""
import hmac
import secrets
import threading
import time


class TrayGate:
    def __init__(self, timeout=3.0):
        self.timeout = timeout
        self.token = secrets.token_urlsafe(32)
        self.session_id = None
        self.last_seen = 0.0
        self._lock = threading.Lock()

    def bind(self, session_id):
        with self._lock:
            self.session_id = session_id
            self.last_seen = 0.0
            self.token = secrets.token_urlsafe(32)
            return self.token

    def authentic(self, token, session_id):
        with self._lock:
            return session_id == self.session_id and hmac.compare_digest(self.token, token)

    def heartbeat(self, token, session_id, visible, now=None):
        now = time.monotonic() if now is None else now
        with self._lock:
            if session_id != self.session_id or not hmac.compare_digest(self.token, token):
                return False
            self.last_seen = now if visible is True else 0.0
            return visible is True

    def ready(self, now=None):
        now = time.monotonic() if now is None else now
        with self._lock:
            return self.session_id is not None and self.last_seen > 0 and 0 <= now - self.last_seen < self.timeout

    def stop(self):
        with self._lock:
            self.session_id = None
            self.last_seen = 0.0
            self.token = secrets.token_urlsafe(32)
