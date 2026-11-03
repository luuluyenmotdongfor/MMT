"""Persistent demo counter and HTTP sync. This does not measure or block Windows apps."""
from datetime import date, timedelta
import json
import secrets
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from mmt_common import Database, today

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, seconds INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS outbox (
    id TEXT PRIMARY KEY, day TEXT NOT NULL, minutes INTEGER NOT NULL,
    reason TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL
);
"""


class AgentError(Exception):
    pass


class Agent:
    def __init__(self, path, server_url):
        self.db = Database(path)
        self.db.initialize(SCHEMA)
        self.server_url = server_url.rstrip("/")
        self.lock = threading.RLock()
        self.sync_lock = threading.Lock()
        self.active = False
        self.last_tick = time.monotonic()
        self.tick_day = today()
        self.fraction = 0.0
        self.last_sync = None
        self.error = ""

    @staticmethod
    def get(connection, key, default=None):
        row = connection.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    @staticmethod
    def put(connection, key, value):
        connection.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                           (key, json.dumps(value)))

    def http(self, route, payload, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(self.server_url + route, json.dumps(payload).encode(), headers, method="POST")
        try:
            with build_opener(ProxyHandler({})).open(request, timeout=3) as response:
                return json.load(response)
        except HTTPError as error:
            try:
                detail = json.load(error).get("detail", "Server từ chối yêu cầu.")
            except (ValueError, OSError):
                detail = "Server từ chối yêu cầu."
            raise AgentError(detail if isinstance(detail, str) else "Dữ liệu chưa hợp lệ. Kiểm tra ngày giờ máy.") from error
        except (URLError, TimeoutError, OSError, ValueError) as error:
            raise AgentError("Chưa kết nối được server. Agent đang giữ dữ liệu và giới hạn đã lưu.") from error

    def pair(self, code):
        with self.sync_lock:
            with self.db.connect(write=True) as connection:
                identity = self.get(connection, "identity", {})
                if identity.get("device_id"):
                    raise AgentError("Agent này đã được ghép đôi.")
                if identity.get("code") != code:
                    identity = {"code": code, "enrollment_id": str(uuid4()), "token": secrets.token_urlsafe(32)}
                    self.put(connection, "identity", identity)
            # Save token and enrollment ID before sending: a lost response can be retried safely.
            policy = self.http("/api/agent/enroll", identity)
            identity.update(device_id=policy["id"], name=policy["name"])
            with self.db.connect(write=True) as connection:
                self.put(connection, "identity", identity)
                self.put(connection, "policy", policy)
            self.error = ""
        self.sync()

    def snapshot(self):
        with self.lock, self.db.connect() as connection:
            identity = self.get(connection, "identity", {})
            policy = self.get(connection, "policy", {})
            row = connection.execute("SELECT seconds FROM usage WHERE day=?", (today(),)).fetchone()
            used = row[0] if row else 0
            bonus = policy.get("bonus_seconds", 0) if policy.get("day") == today() else 0
            limit = min(86400, policy.get("daily_seconds", 7200) + bonus)
            requests = [dict(row) for row in connection.execute("SELECT * FROM outbox ORDER BY created DESC LIMIT 20")]
            return {"paired": bool(identity.get("device_id")), "name": identity.get("name", "Máy của con"),
                    "day": today(), "daily_seconds": policy.get("daily_seconds", 7200), "bonus_seconds": bonus,
                    "used_seconds": used, "limit_seconds": limit, "remaining_seconds": max(0, limit - used),
                    "active": self.active, "online": bool(self.last_sync and time.time() - self.last_sync < 15),
                    "last_sync": self.last_sync, "error": self.error, "requests": requests}

    def set_active(self, active):
        with self.lock:
            state = self.snapshot()
            if not state["paired"]:
                raise AgentError("Hãy ghép đôi trước.")
            if active and state["remaining_seconds"] <= 0:
                raise AgentError("Đã hết thời gian demo hôm nay. Con có thể xin thêm giờ.")
            self.active = active
            self.last_tick = time.monotonic()

    def tick(self, now=None):
        with self.lock:
            now = time.monotonic() if now is None else now
            elapsed, self.last_tick = now - self.last_tick, now
            if self.tick_day != today():
                self.tick_day, self.fraction = today(), 0.0
                return  # Never carry the previous day's remainder into a new day.
            if not self.active or not 0 <= elapsed <= 3:
                return  # Ignore a long sleep/suspend gap.
            self.fraction += elapsed
            seconds = int(self.fraction)
            self.fraction -= seconds
            state = self.snapshot()
            seconds = min(seconds, state["remaining_seconds"])
            if seconds:
                with self.db.connect(write=True) as connection:
                    connection.execute("""INSERT INTO usage VALUES(?,?) ON CONFLICT(day)
                        DO UPDATE SET seconds=usage.seconds+excluded.seconds""", (today(), seconds))
            if state["remaining_seconds"] <= seconds:
                self.active = False

    def add_request(self, minutes, reason):
        if not self.snapshot()["paired"]:
            raise AgentError("Hãy ghép đôi trước.")
        with self.db.connect(write=True) as connection:
            pending = connection.execute(
                "SELECT COUNT(*) FROM outbox WHERE day=? AND status IN ('queued','pending')", (today(),)).fetchone()[0]
            if pending >= 5:
                raise AgentError("Con đang có 5 yêu cầu chờ xử lý. Hãy chờ phụ huynh duyệt nhé.")
            request_id = str(uuid4())
            connection.execute("INSERT INTO outbox VALUES(?,?,?,?,?,?)",
                               (request_id, today(), minutes, reason, "queued", time.time()))
        return request_id

    def sync(self):
        with self.sync_lock:
            with self.db.connect(write=True) as connection:
                identity = self.get(connection, "identity", {})
                if not identity.get("device_id"):
                    return
                start = (date.fromisoformat(today()) - timedelta(days=30)).isoformat()
                connection.execute("UPDATE outbox SET status='expired' WHERE day<? AND status IN ('queued','pending')", (today(),))
                usage = [dict(row) for row in connection.execute("SELECT day,seconds FROM usage WHERE day>=?", (start,))]
                queued = [dict(row) for row in connection.execute("SELECT * FROM outbox WHERE status='queued'")]
            try:
                queue_error = ""
                for row in queued:
                    payload = {key: row[key] for key in ("id", "day", "minutes", "reason")}
                    try:
                        result = self.http("/api/agent/requests", payload, identity["token"])
                    except AgentError as error:
                        queue_error = str(error)
                        break  # A rejected/rate-limited request must not block policy sync.
                    with self.db.connect(write=True) as connection:
                        connection.execute("UPDATE outbox SET status=? WHERE id=?", (result["status"], row["id"]))
                result = self.http("/api/agent/heartbeat", {"usage": usage}, identity["token"])
                policy = result["policy"]
                with self.lock, self.db.connect(write=True) as connection:
                    self.put(connection, "policy", policy)
                    # Reconcile monotonically with the server, including after an agent restart.
                    connection.execute("""INSERT INTO usage VALUES(?,?) ON CONFLICT(day)
                        DO UPDATE SET seconds=MAX(usage.seconds,excluded.seconds)""", (policy["day"], policy["used_seconds"]))
                    for row in result["requests"]:
                        connection.execute("UPDATE outbox SET status=? WHERE id=?", (row["status"], row["id"]))
                self.last_sync, self.error = time.time(), queue_error
                with self.lock:
                    if self.snapshot()["remaining_seconds"] == 0:
                        self.active = False
            except AgentError as error:
                self.error = str(error)
