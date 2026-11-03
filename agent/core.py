"""Persistent counters and HTTP sync. Optional Windows lock controller is attached by main."""
from datetime import date, timedelta
import json
import secrets
import os
import ssl
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

from mmt_common import Database, today
from agent.activity import ActivityClock
from mmt_family import RequestDetails, break_until, quota_suspended

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, seconds INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS outbox (
    id TEXT PRIMARY KEY, day TEXT NOT NULL, minutes INTEGER NOT NULL,
    reason TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS activity_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL
);
"""


class AgentError(Exception):
    pass


class Agent:
    def __init__(self, path, server_url, mode="demo", activity=None, idle_seconds=60):
        if mode not in ("demo", "windows"):
            raise ValueError("Unknown measurement mode")
        self.db = Database(path)
        self.db.initialize(SCHEMA)
        with self.db.connect(write=True) as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(outbox)")}
            for name, definition in {"kind": "TEXT NOT NULL DEFAULT 'time'", "app_id": "TEXT"}.items():
                if name not in columns:
                    connection.execute(f"ALTER TABLE outbox ADD COLUMN {name} {definition}")
            existing = self.get(connection, "measurement_mode")
            has_data = self.get(connection, "identity") or connection.execute("SELECT 1 FROM usage LIMIT 1").fetchone()
            if existing is None and has_data:
                existing = "demo"  # All pre-0.3 databases contain demo data.
            if existing is not None and existing != mode:
                raise AgentError("Database này thuộc chế độ khác. Dùng run_windows.cmd để có hồ sơ Windows riêng.")
            self.put(connection, "measurement_mode", mode)
        self.mode, self.idle_threshold = mode, idle_seconds
        if mode == "windows" and activity is None:
            from agent.windows_activity import WindowsActivity
            activity = WindowsActivity(idle_seconds)
        self.activity = activity
        self.activity_clock = ActivityClock()
        self.activity_state = "starting" if mode == "windows" else "demo_paused"
        self.idle_seconds = None
        self.activity_error = ""
        self.recorded_state = None
        self.server_url = server_url.rstrip("/")
        self.ssl_context = ssl.create_default_context(cafile=os.getenv("MMT_SERVER_CA") or None)
        self.ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.transport = "heartbeat"
        self.lock = threading.RLock()
        self.sync_lock = threading.Lock()
        self.active = False
        self.last_tick = time.monotonic()
        self.tick_day = today()
        self.fraction = 0.0
        self.last_sync = None
        self.error = ""
        self.enforcer = None
        self.apps = None
        self.dns = None

    def web_policy(self):
        with self.db.connect() as connection:
            return self.get(connection, "policy", {}).get("web_policy", {})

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
            with build_opener(ProxyHandler({}), HTTPSHandler(context=self.ssl_context)).open(request, timeout=3) as response:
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
            payload = {key: identity[key] for key in ("code", "enrollment_id", "token")}
            policy = self.http("/api/agent/enroll", {**payload, "measurement_mode": self.mode})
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
            events = [dict(row) for row in connection.execute("SELECT at,state FROM activity_events ORDER BY id DESC LIMIT 10")]
            start = (date.fromisoformat(today())-timedelta(days=6)).isoformat()
            totals = {r["day"]: r["seconds"] for r in connection.execute("SELECT day,seconds FROM usage WHERE day>=?", (start,))}
            week = [{"day": (date.fromisoformat(start)+timedelta(days=i)).isoformat()} for i in range(7)]
            for item in week:
                item["seconds"] = totals.get(item["day"], 0)
            return {"paired": bool(identity.get("device_id")), "name": identity.get("name", "Máy của con"),
                    "day": today(), "daily_seconds": policy.get("daily_seconds", 7200), "bonus_seconds": bonus,
                    "used_seconds": used, "limit_seconds": limit, "remaining_seconds": max(0, limit - used),
                    "active": self.active, "online": bool(self.last_sync and time.time() - self.last_sync < 15),
                    "last_sync": self.last_sync, "error": self.error, "requests": requests,
                    "transport": self.transport,
                    "week": week, "family_policy": policy.get("family_policy", {}),
                    "transparency": self.get(connection, "transparency", {}),
                    "break_until": break_until(policy, time.time()), "quota_suspended": quota_suspended(policy),
                    "measurement_mode": self.mode, "activity_state": self.activity_state if self.mode == "windows" else
                    ("demo_running" if self.active else "demo_paused"), "idle_seconds": self.idle_seconds,
                    "idle_threshold": self.idle_threshold, "activity_error": self.activity_error, "activity_events": events,
                    "lock_on_limit": bool(policy.get("lock_on_limit", False)),
                    "schedule_policy": policy.get("schedule_policy", {}),
                    "web_policy": policy.get("web_policy", {}),
                    "dns": self.dns.status() if self.dns else {"running": False, "port": 0, "error": ""},
                    "applications": self.apps.snapshot() if self.apps else {"items": [], "error": "", "foreground": ""},
                    "control": self.enforcer.view() if self.enforcer else {"ready": False, "status": "Chế độ chỉ đo thời gian."},
                    "control_history": self.enforcer.history() if self.enforcer else []}

    def set_active(self, active):
        if self.mode == "windows":
            raise AgentError("Chế độ Windows tự tính theo hoạt động; nút bật/tắt chỉ dành cho demo.")
        with self.lock:
            state = self.snapshot()
            if not state["paired"]:
                raise AgentError("Hãy ghép đôi trước.")
            if active and state["remaining_seconds"] <= 0:
                raise AgentError("Đã hết thời gian demo hôm nay. Con có thể xin thêm giờ.")
            self.active = active
            self.last_tick = time.monotonic()

    def tick(self, now=None):
        if self.mode == "windows":
            self.tick_windows()
            return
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

    def tick_windows(self):
        with self.lock:
            sample = self.activity.sample()
            elapsed, reason = self.activity_clock.advance(sample, today())
            self.idle_seconds, self.activity_error = sample.idle_seconds, sample.error
            if self.tick_day != today():
                self.tick_day, self.fraction = today(), 0.0
            state = self.snapshot()
            if not state["paired"]:
                elapsed, reason = 0.0, "awaiting_pair"
                self.activity_clock.previous = None
            elif state["break_until"] and reason in ("active", "idle", "resuming"):
                elapsed, reason = 0.0, "parent_break"
                self.activity_clock.previous = None
            self.activity_state = reason
            self.active = reason == "active"
            self.fraction += elapsed
            seconds = int(self.fraction)
            self.fraction -= seconds
            # Measurement stays truthful even during the warning/relief interval.
            with self.db.connect(write=True) as connection:
                if seconds:
                    connection.execute("""INSERT INTO usage VALUES(?,?) ON CONFLICT(day)
                        DO UPDATE SET seconds=MIN(86400,usage.seconds+excluded.seconds)""", (today(), seconds))
                if self.recorded_state != reason:
                    connection.execute("INSERT INTO activity_events(at,state) VALUES(?,?)", (time.time(), reason))
                    connection.execute("DELETE FROM activity_events WHERE id NOT IN (SELECT id FROM activity_events ORDER BY id DESC LIMIT 50)")
                    self.recorded_state = reason
            if self.apps:
                self.apps.observe(elapsed, reason)

    def acknowledge(self, acknowledged):
        with self.db.connect(write=True) as connection:
            self.put(connection, "transparency", {"version": "0.6", "acknowledged": acknowledged, "at": time.time()})

    def add_request(self, minutes, reason, kind="time", app_id=None):
        details = RequestDetails(minutes=minutes, reason=reason, kind=kind, app_id=app_id)
        if not self.snapshot()["paired"]:
            raise AgentError("Hãy ghép đôi trước.")
        with self.db.connect(write=True) as connection:
            if details.kind == "app" and (not self.apps or not connection.execute(
                    "SELECT 1 FROM applications WHERE app_id=?", (details.app_id,)).fetchone()):
                raise AgentError("Ứng dụng chưa được agent ghi nhận.")
            pending = connection.execute(
                "SELECT COUNT(*) FROM outbox WHERE day=? AND status IN ('queued','pending')", (today(),)).fetchone()[0]
            if pending >= 5:
                raise AgentError("Con đang có 5 yêu cầu chờ xử lý. Hãy chờ phụ huynh duyệt nhé.")
            request_id = str(uuid4())
            connection.execute("INSERT INTO outbox(id,day,minutes,reason,status,created,kind,app_id) VALUES(?,?,?,?,?,?,?,?)",
                               (request_id, today(), details.minutes, details.reason, "queued", time.time(), details.kind, details.app_id))
        return request_id

    def sync(self):
        with self.sync_lock:
            with self.db.connect(write=True) as connection:
                identity = self.get(connection, "identity", {})
                if not identity.get("device_id"):
                    return
                start = (date.fromisoformat(today()) - timedelta(days=29)).isoformat()
                connection.execute("UPDATE outbox SET status='expired' WHERE day<? AND status IN ('queued','pending')", (today(),))
                usage = [dict(row) for row in connection.execute("SELECT day,seconds FROM usage WHERE day>=?", (start,))]
                queued = [dict(row) for row in connection.execute("SELECT * FROM outbox WHERE status='queued'")]
            try:
                queue_error = ""
                for row in queued:
                    payload = {key: row[key] for key in ("id", "day", "minutes", "reason", "kind", "app_id")}
                    try:
                        result = self.http("/api/agent/requests", payload, identity["token"])
                    except AgentError as error:
                        queue_error = str(error)
                        break  # A rejected/rate-limited request must not block policy sync.
                    with self.db.connect(write=True) as connection:
                        connection.execute("UPDATE outbox SET status=? WHERE id=?", (result["status"], row["id"]))
                state = self.snapshot()
                result = self.http("/api/agent/heartbeat", {"usage": usage,
                    "activity_state": state["activity_state"],
                    "idle_seconds": int(state["idle_seconds"]) if state["idle_seconds"] is not None else None,
                    "control_ready": state["control"]["ready"], "control_status": state["control"]["status"],
                    "command_results": self.enforcer.results() if self.enforcer else [],
                    "dns_running": state["dns"]["running"], "dns_port": state["dns"]["port"],
                    "dns_error": state["dns"]["error"][:180],
                    "transparency": state["transparency"] or None,
                    **(self.apps.payload() if self.apps else {})}, identity["token"])
                policy = result["policy"]
                with self.lock, self.db.connect(write=True) as connection:
                    self.put(connection, "policy", policy)
                    if self.apps:
                        self.apps.reconcile(connection, policy)
                    # Reconcile monotonically with the server, including after an agent restart.
                    connection.execute("""INSERT INTO usage VALUES(?,?) ON CONFLICT(day)
                        DO UPDATE SET seconds=MAX(usage.seconds,excluded.seconds)""", (policy["day"], policy["used_seconds"]))
                    for row in result["requests"]:
                        connection.execute("UPDATE outbox SET status=? WHERE id=?", (row["status"], row["id"]))
                self.last_sync, self.error = time.time(), queue_error
                with self.lock:
                    if self.enforcer:
                        self.enforcer.receive(result.get("commands", []))
                    if self.mode == "demo" and self.snapshot()["remaining_seconds"] == 0:
                        self.active = False
            except AgentError as error:
                self.error = str(error)
