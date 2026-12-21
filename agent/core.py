"""Persistent counters and HTTP sync. Optional Windows lock controller is attached by main."""

from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
import os
import ssl
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from agent.tls import pinned_context, require_pin, pinned_handler
from uuid import uuid4

from shared.common import Database, today
from agent.activity import ActivityClock
from agent.clock_guard import TrustedClock
from shared.family import RequestDetails, break_until, quota_suspended
from shared.crypto import local_seal, local_open
from shared.policy import erasure_proof, verify_policy
from shared.common import digest
from shared.events import Event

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
CREATE TABLE IF NOT EXISTS event_outbox (
    idempotency_key TEXT PRIMARY KEY, payload TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS clock_alert_outbox (
    id TEXT PRIMARY KEY, ts REAL NOT NULL
);
"""


class AgentError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class Agent:
    def __init__(self, path, server_url, mode="demo", activity=None, idle_seconds=300):
        if mode not in ("demo", "windows"):
            raise ValueError("Unknown measurement mode")
        self.db = Database(path)
        self.db.initialize(SCHEMA)
        with self.db.connect(write=True) as connection:
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(outbox)")
            }
            for name, definition in {
                "kind": "TEXT NOT NULL DEFAULT 'time'",
                "app_id": "TEXT",
                "feedback": "TEXT NOT NULL DEFAULT ''",
            }.items():
                if name not in columns:
                    connection.execute(
                        f"ALTER TABLE outbox ADD COLUMN {name} {definition}"
                    )
            if 'retry_after' not in {row[1] for row in connection.execute('PRAGMA table_info(event_outbox)')}:
                connection.execute('ALTER TABLE event_outbox ADD COLUMN retry_after REAL NOT NULL DEFAULT 0')
            existing = self.get(connection, "measurement_mode")
            has_data = (
                self.get(connection, "identity")
                or connection.execute("SELECT 1 FROM usage LIMIT 1").fetchone()
            )
            if existing is None and has_data:
                existing = "demo"  # All pre-0.3 databases contain demo data.
            if existing is not None and existing != mode:
                raise AgentError(
                    "Database này thuộc chế độ khác. Dùng run_windows.cmd để có hồ sơ Windows riêng."
                )
            self.put(connection, "measurement_mode", mode)
        with self.db.connect(write=True) as connection:
            identity = self.get(connection, "identity", {})
            if identity.get("token") and not identity.get("refresh_token"):
                identity = {
                    "legacy_device_id": identity.get("device_id"),
                    "name": identity.get("name", ""),
                }
                self.put(connection, "identity", identity)
                self.put(connection, "policy", {})
            for row in connection.execute(
                "SELECT key,value FROM settings WHERE key IN ('identity','policy','policy_meta')"
            ).fetchall():
                if not row["value"].startswith(("aes1:", "dpapi1:", "dpapi2:")):
                    self.put(connection, row["key"], json.loads(row["value"]))
            policy = self.get(connection, "policy", {})
            if identity.get("policy_key") and policy:
                meta = self.get(connection, "policy_meta", {})
                # Authenticate stale caches too; expiry is handled by effective_policy.
                verify_policy(
                    policy,
                    identity["policy_key"],
                    identity["device_id"],
                    meta.get("version", 0),
                    now=policy["expires_at"] - 1,
                    minimum_expiry=meta.get("expires_at", 0),
                )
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
        self.cert_pin = require_pin(self.server_url)
        self.ssl_context = pinned_context(os.getenv("MMT_SERVER_CA") or None)
        self.gate = None
        self.transport = "heartbeat"
        self.lock = threading.RLock()
        self.sync_lock = threading.RLock()
        self.active = False
        self.last_tick = time.monotonic()
        with self.db.connect(write=True) as connection:
            self.trusted_clock = TrustedClock(self.get(connection, 'clock_anchor', {}))
            if self.trusted_clock.restore():
                self.put(connection, 'clock_anchor', self.trusted_clock.anchor)
        self.clock_alerted = False
        self.tick_day = self.trusted_clock.day() if self.trusted_clock.anchor else today()
        self.fraction = 0.0
        self.last_sync = None
        self.error = ""
        self.enforcer = None
        self.apps = None
        self.dns = None

    def web_policy(self):
        # NT1: a DNS worker can outlive the counter loop; without a visible Tray
        # it must stop blocking immediately as well.
        if self.gate and not self.gate.ready():
            return {}
        with self.db.connect() as connection:
            return self.effective_policy(connection).get("web_policy", {})

    def effective_policy(self, connection):
        policy = self.get(connection, "policy", {})
        if self.get(connection, "identity", {}).get("needs_reenroll"):
            # A confirmed revoked/invalid refresh credential ends local control.
            # Retained history is not deletion; full erasure is a separate flow.
            return {"daily_seconds": 86400, "lock_on_limit": False}
        if policy.get("expires_at", float("inf")) <= self.trusted_clock.now():
            return {
                **policy,
                "offline_expired": True,
                "daily_seconds": 86400,
                "weekday_seconds": 86400,
                "weekend_seconds": 86400,
                "lock_on_limit": False,
                "schedule_policy": {},
                "web_policy": {},
                "app_rules": [],
                "family_policy": {},
                "exceptions": {},
            }
        return policy

    @staticmethod
    def get(connection, key, default=None):
        row = connection.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
        if not row:
            return default
        raw = row[0]
        if raw.startswith(("aes1:", "dpapi1:", "dpapi2:")):
            raw = local_open(raw, "agent-setting:" + key)
        return json.loads(raw)

    @staticmethod
    def put(connection, key, value):
        raw = json.dumps(value)
        if key in ("identity", "policy", "policy_meta", "enrollment_pending", "clock_anchor",
                   "report_cache", "audit_cache"):
            raw = local_seal(raw, "agent-setting:" + key)
        connection.execute(
            "INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, raw),
        )

    def http(self, route, payload=None, token=None, method='POST'):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(
            self.server_url + route,
            json.dumps(payload).encode() if method == 'POST' else None,
            headers,
            method=method,
        )
        try:
            with build_opener(
                ProxyHandler({}), pinned_handler(self.ssl_context, self.cert_pin)
            ).open(request, timeout=3) as response:
                return json.load(response)
        except HTTPError as error:
            try:
                detail = json.load(error).get("detail", "Server từ chối yêu cầu.")
            except (ValueError, OSError):
                detail = "Server từ chối yêu cầu."
            raise AgentError(
                detail
                if isinstance(detail, str)
                else "Dữ liệu chưa hợp lệ. Kiểm tra ngày giờ máy.",
                error.code,
            ) from error
        except (URLError, TimeoutError, OSError, ValueError) as error:
            raise AgentError(
                "Chưa kết nối được server. Agent đang giữ dữ liệu và giới hạn đã lưu."
            ) from error

    def pair(self, code, child_acknowledged=False):
        if child_acknowledged is not True:
            raise AgentError(
                "Hãy đọc giải thích và xác nhận cùng phụ huynh trước khi ghép đôi."
            )
        with self.sync_lock:
            with self.db.connect(write=True) as connection:
                previous = self.get(connection, "identity", {})
                identity = self.get(connection, "enrollment_pending", {})
                if identity.get("code") != code:
                    identity = {
                        "code": code,
                        "enrollment_id": str(uuid4()),
                        "fingerprint": previous.get("fingerprint")
                        or digest(str(uuid4())),
                        "expected_device_id": previous.get("device_id")
                        or previous.get("legacy_device_id"),
                    }
                    self.put(connection, "enrollment_pending", identity)
            result = self.http(
                "/api/agent/enroll",
                {
                    **{
                        k: identity[k]
                        for k in (
                            "code",
                            "enrollment_id",
                            "fingerprint",
                            "expected_device_id",
                        )
                    },
                    "measurement_mode": self.mode,
                    "child_acknowledged": True,
                    "notice_version": "ogk-2.1",
                },
            )
            credential_fields = (
                "access_token",
                "access_expires_at",
                "refresh_token",
                "refresh_expires_at",
                "token_type",
                "policy_key",
                "consent_receipt_id",
            )
            policy = {k: v for k, v in result.items() if k not in credential_fields}
            verify_policy(policy, result["policy_key"], result["id"])
            identity = {
                "device_id": result["id"],
                "name": result["name"],
                "fingerprint": identity["fingerprint"],
                **{k: result[k] for k in credential_fields},
            }
            with self.db.connect(write=True) as connection:
                self.put(connection, "identity", identity)
                self.put(connection, "policy_meta", {})
                self.accept_policy(connection, policy, identity)
                connection.execute(
                    "DELETE FROM settings WHERE key='enrollment_pending'"
                )
            self.error = ""
        self.sync()

    def accept_policy(self, connection, policy, identity):
        meta = self.get(connection, "policy_meta", {})
        verify_policy(
            policy,
            identity["policy_key"],
            identity["device_id"],
            meta.get("version", 0),
            minimum_expiry=meta.get("expires_at", 0),
            now=self.trusted_clock.now(),
        )
        self.put(connection, "policy", policy)
        self.put(
            connection,
            "policy_meta",
            {"version": policy["policy_version"], "expires_at": policy["expires_at"]},
        )

    def access_identity(self):
        with self.sync_lock:
            with self.db.connect() as c:
                identity = self.get(c, "identity", {})
            if identity.get("needs_reenroll"):
                raise AgentError(
                    "Thiết bị đã mất quyền kết nối. Hãy ghép lại cùng phụ huynh."
                )
            if not identity.get("device_id"):
                return identity
            if not identity.get("refresh_token"):
                raise AgentError("Thiết bị 0.6 cần phụ huynh tạo mã ghép lại.")
            if identity.get("access_expires_at", 0) <= time.time() + 30:
                try:
                    credentials = self.http(
                        "/api/agent/refresh",
                        {
                            "device_id": identity["device_id"],
                            "refresh_token": identity["refresh_token"],
                        },
                    )
                except AgentError as error:
                    if error.status == 401:
                        identity["needs_reenroll"] = True
                        self.active = False
                        with self.db.connect(write=True) as c:
                            self.put(c, "identity", identity)
                    raise
                identity.update(credentials)
                with self.db.connect(write=True) as c:
                    self.put(c, "identity", identity)
            return identity

    def get_policy_version(self):
        with self.db.connect() as connection:
            return self.get(connection, 'policy_meta', {}).get('version', 0)

    def snapshot(self):
        with self.lock, self.db.connect() as connection:
            identity = self.get(connection, "identity", {})
            policy = self.effective_policy(connection)
            trusted_day = self.trusted_clock.day() if self.trusted_clock.anchor else today()
            row = connection.execute(
                "SELECT seconds FROM usage WHERE day=?", (trusted_day,)
            ).fetchone()
            used = row[0] if row else 0
            bonus = (
                policy.get("bonus_seconds", 0) if policy.get("day") == trusted_day else 0
            )
            base = (policy.get('weekend_seconds' if date.fromisoformat(trusted_day).weekday() >= 5 else 'weekday_seconds')
                    or policy.get('daily_seconds', 7200))
            limit = min(86400, base + bonus)
            requests = [
                dict(row)
                for row in connection.execute(
                "SELECT * FROM outbox ORDER BY created DESC LIMIT 20"
                )
            ]
            events = [
                dict(row)
                for row in connection.execute(
                    "SELECT at,state FROM activity_events ORDER BY id DESC LIMIT 10"
                )
            ]
            start = (date.fromisoformat(trusted_day) - timedelta(days=6)).isoformat()
            totals = {
                r["day"]: r["seconds"]
                for r in connection.execute(
                    "SELECT day,seconds FROM usage WHERE day>=?", (start,)
                )
            }
            week = [
                {"day": (date.fromisoformat(start) + timedelta(days=i)).isoformat()}
                for i in range(7)
            ]
            for item in week:
                item["seconds"] = totals.get(item["day"], 0)
            return {
                "paired": bool(identity.get("device_id"))
                and not identity.get("needs_reenroll", False),
                'policy_version': self.get(connection,'policy_meta',{}).get('version',0),
                "name": identity.get("name", "Máy của con"),
                "day": trusted_day,
                "daily_seconds": base,
                "bonus_seconds": bonus,
                "used_seconds": used,
                "limit_seconds": limit,
                "remaining_seconds": max(0, limit - used),
                "active": self.active,
                "online": bool(self.last_sync and time.time() - self.last_sync < 125),
                "last_sync": self.last_sync,
                "error": self.error,
                "requests": requests,
                'report': self.get(connection,'report_cache',{}),
                'audit': self.get(connection,'audit_cache',[]),
                "offline_expired": policy.get("offline_expired", False),
                "clock_warning": self.trusted_clock.suspect(),
                "legacy_device_id": identity.get("legacy_device_id"),
                "transport": self.transport,
                "week": week,
                "family_policy": policy.get("family_policy", {}),
                "transparency": self.get(connection, "transparency", {}),
                "break_until": break_until(policy, self.trusted_clock.now(), trusted_day),
                "quota_suspended": quota_suspended(policy, trusted_day),
                "measurement_mode": self.mode,
                "activity_state": self.activity_state
                if self.mode == "windows"
                else ("demo_running" if self.active else "demo_paused"),
                "idle_seconds": self.idle_seconds,
                "idle_threshold": self.idle_threshold,
                "activity_error": self.activity_error,
                "activity_events": events,
                "lock_on_limit": bool(policy.get("lock_on_limit", False)),
                "schedule_policy": policy.get("schedule_policy", {}),
                "web_policy": policy.get("web_policy", {}),
                "dns": self.dns.status()
                if self.dns
                else {"running": False, "port": 0, "error": ""},
                "dns_warning": getattr(self, 'dns_warning', ''),
                "applications": self.apps.snapshot()
                if self.apps
                else {"items": [], "error": "", "foreground": ""},
                "control": self.enforcer.view()
                if self.enforcer
                else {"ready": False, "status": "Chế độ chỉ đo thời gian."},
                "control_history": self.enforcer.history() if self.enforcer else [],
            }

    def set_active(self, active):
        if self.mode == "windows":
            raise AgentError(
                "Chế độ Windows tự tính theo hoạt động; nút bật/tắt chỉ dành cho demo."
            )
        with self.lock:
            state = self.snapshot()
            if not state["paired"]:
                raise AgentError("Hãy ghép đôi trước.")
            if active and state["remaining_seconds"] <= 0:
                raise AgentError(
                    "Đã hết thời gian demo hôm nay. Con có thể xin thêm giờ."
                )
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
            if not state["paired"]:
                self.active = False
                return
            seconds = min(seconds, state["remaining_seconds"])
            if seconds:
                with self.db.connect(write=True) as connection:
                    connection.execute(
                        """INSERT INTO usage VALUES(?,?) ON CONFLICT(day)
                        DO UPDATE SET seconds=usage.seconds+excluded.seconds""",
                        (today(), seconds),
                    )
            if state["remaining_seconds"] <= seconds:
                self.active = False

    def fail_stop(self):
        with self.lock:
            self.active = False
            self.activity_state = 'disconnected'
            self.activity_clock.previous = None
            self.fraction = 0.0
            if self.enforcer:
                self.enforcer.cancel_for_missing_tray()

    def tick_windows(self):
        if self.gate and not self.gate.ready():
            self.fail_stop()
            return
        with self.lock:
            if not self.snapshot()['paired']:
                self.activity_state='awaiting_pair'
                self.activity_clock.previous=None
                return
            day = self.trusted_clock.day() if self.trusted_clock.anchor else today()
            if self.trusted_clock.suspect() and not self.clock_alerted:
                with self.db.connect(write=True) as connection:
                    connection.execute('INSERT INTO activity_events(at,state) VALUES(?,?)',
                                       (self.trusted_clock.now(), 'clock_anomaly'))
                    connection.execute('INSERT INTO clock_alert_outbox VALUES(?,?)',
                                       (str(uuid4()), self.trusted_clock.now()))
                    self.put(connection, 'clock_anomaly_pending', True)
                self.clock_alerted = True
            elif not self.trusted_clock.suspect():
                self.clock_alerted = False
            sample = self.activity.sample()
            elapsed, reason = self.activity_clock.advance(sample, day)
            self.idle_seconds, self.activity_error = sample.idle_seconds, sample.error
            if self.tick_day != day:
                self.tick_day, self.fraction = day, 0.0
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
            was_locked = self.recorded_state == 'locked'
            with self.db.connect(write=True) as connection:
                if seconds:
                    connection.execute(
                        """INSERT INTO usage VALUES(?,?) ON CONFLICT(day)
                        DO UPDATE SET seconds=MIN(86400,usage.seconds+excluded.seconds)""",
                        (day, seconds),
                    )
                if self.recorded_state != reason:
                    connection.execute(
                        "INSERT INTO activity_events(at,state) VALUES(?,?)",
                        (time.time(), reason),
                    )
                    connection.execute(
                        "DELETE FROM activity_events WHERE id NOT IN (SELECT id FROM activity_events ORDER BY id DESC LIMIT 50)"
                    )
                    self.recorded_state = reason
            if reason == 'locked' and not was_locked:
                self.add_event('locked')
            if self.apps:
                self.apps.observe(elapsed, reason)

    def acknowledge(self, acknowledged):
        with self.db.connect(write=True) as connection:
            self.put(
                connection,
                "transparency",
                {"version": "0.6", "acknowledged": acknowledged, "at": time.time()},
            )

    def add_request(self, minutes, reason, kind="time", app_id=None):
        details = RequestDetails(
            minutes=minutes, reason=reason, kind=kind, app_id=app_id
        )
        if not self.snapshot()["paired"]:
            raise AgentError("Hãy ghép đôi trước.")
        day = self.trusted_clock.day() if self.trusted_clock.anchor else today()
        with self.db.connect(write=True) as connection:
            if details.kind == "app" and (
                not self.apps
                or not connection.execute(
                    "SELECT 1 FROM applications WHERE app_id=?", (details.app_id,)
                ).fetchone()
            ):
                raise AgentError("Ứng dụng chưa được agent ghi nhận.")
            pending = connection.execute(
                "SELECT COUNT(*) FROM outbox WHERE day=? AND status IN ('queued','pending')",
                (day,),
            ).fetchone()[0]
            if pending >= 5:
                raise AgentError(
                    "Con đang có 5 yêu cầu chờ xử lý. Hãy chờ phụ huynh duyệt nhé."
                )
            request_id = str(uuid4())
            connection.execute(
                "INSERT INTO outbox(id,day,minutes,reason,status,created,kind,app_id) VALUES(?,?,?,?,?,?,?,?)",
                (
                    request_id,
                    day,
                    details.minutes,
                    details.reason,
                    "queued",
                    time.time(),
                    details.kind,
                    details.app_id,
                ),
            )
        self.add_event('unlock_request')
        return request_id

    def add_event(self, kind, subject=None, duration_sec=0):
        """NT2: one validated seven-field event, encrypted until acknowledged."""
        if self.gate and not self.gate.ready():
            return
        with self.db.connect(write=True) as c:
            self.store_event(c, kind, subject, duration_sec)

    def store_event(self, c, kind, subject=None, duration_sec=0):
        identity, policy = self.get(c,'identity',{}), self.get(c,'policy',{})
        if not identity.get('device_id') or not policy.get('policy_id'):
            return
        event = Event(ts=datetime.fromtimestamp(self.trusted_clock.now(),timezone.utc),
                      device_id=identity['device_id'],child_id=policy['child_id'],
                      type=kind,subject=subject,duration_sec=duration_sec,
                      policy_id=policy['policy_id'])
        key=str(uuid4())
        c.execute('INSERT INTO event_outbox(idempotency_key,payload,created) VALUES(?,?,?)',
                  (key,local_seal(event.model_dump_json(),'event:'+key),time.time()))

    def erase_local(self, generation=None):
        """Wipe pending uploads and measurements before confirming remote erasure."""
        with self.lock, self.db.connect(write=True) as c:
            identity=self.get(c,'identity',{})
            for table in ('usage','outbox','activity_events','event_outbox','clock_alert_outbox',
                          'application_usage','applications','local_commands'):
                if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                    c.execute(f'DELETE FROM {table}')
            c.execute('DELETE FROM settings')
            if generation is not None:
                identity['erasure_generation'] = generation
                identity['needs_reenroll'] = True
            identity['name']='Máy của con'
            self.put(c,'identity',identity)
            self.put(c,'measurement_mode',self.mode)
            self.active=False
            self.fraction=0
            self.activity_clock.previous=None
            if self.enforcer:
                self.enforcer.pending=None
                self.enforcer.notice.send({})
            if self.apps:
                self.apps.previous=None
                self.apps.foreground_name=''
                self.apps.session_seconds=0
                self.apps.fractions.clear()
        import sqlite3
        with closing(sqlite3.connect(self.db.path)) as c, c:
            c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            c.execute('VACUUM')

    def poll_erasure_receipt(self, identity):
        if not identity.get('policy_key'):
            return False
        device_id = identity['device_id']

        def receipt(generation):
            return self.http('/api/agent/erasure/receipt', {
                'device_id': device_id, 'generation': generation,
                'proof': erasure_proof(identity['policy_key'], device_id, generation)})

        status = receipt(0)
        generation = status['generation']
        if not generation or (status['acknowledged'] and identity.get('erasure_generation') != generation):
            return False
        if identity.get('erasure_generation') != generation:
            self.erase_local(generation)
        if not status['acknowledged']:
            receipt(generation)
        with self.db.connect(write=True) as c:
            c.execute("DELETE FROM settings WHERE key='identity'")
        self.fail_stop()
        return True

    def check_erasure(self, identity):
        try:
            status=self.http('/api/agent/erasure',token=identity['access_token'],method='GET')
        except AgentError as error:
            if error.status == 404:  # Server 2.1 compatibility during rolling upgrades.
                return False
            raise
        if status.get('generation'):
            self.erase_local(status['generation'])
            self.http('/api/agent/erasure/ack',{'generation':status['generation']},identity['access_token'])
            with self.db.connect(write=True) as c:
                c.execute("DELETE FROM settings WHERE key='identity'")
            self.fail_stop()
            return True
        return False

    def authorize_uninstall(self, password):
        with self.sync_lock:
            identity=self.access_identity()
            if not identity.get('device_id'):
                raise AgentError('Thiết bị chưa ghép đôi.')
            self.http('/api/agent/uninstall/authorize',{'password':password},identity['access_token'])
            self.erase_local()
            with self.db.connect(write=True) as c:
                self.put(c,'uninstall_authorized_until',time.time()+600)
            self.fail_stop()

    def upload_events(self, token):
        with self.db.connect() as c:
            rows = c.execute('''SELECT * FROM event_outbox WHERE retry_after<=?
                ORDER BY created LIMIT 200''', (time.time(),)).fetchall()
        batches = [rows] if rows else []
        error_message = ''
        # Bound requests per heartbeat even if several stored items need isolation.
        for _ in range(16):
            if not batches:
                break
            batch = batches.pop()
            try:
                items = [{'idempotency_key': row['idempotency_key'],
                          'event': json.loads(local_open(row['payload'], 'event:'+row['idempotency_key']))}
                         for row in batch]
                receipt = self.http('/api/agent/events/batch', {'items': items}, token)
            except (AgentError, ValueError, KeyError, OSError) as error:
                if isinstance(error, AgentError) and error.status not in (403, 409, 422):
                    raise
                if len(batch) > 1:
                    mid = len(batch) // 2
                    batches.extend((batch[mid:], batch[:mid]))
                else:
                    # Keep the encrypted record for retry, and let later events proceed.
                    with self.db.connect(write=True) as c:
                        c.execute('UPDATE event_outbox SET retry_after=? WHERE idempotency_key=?',
                                  (time.time()+3600, batch[0]['idempotency_key']))
                    error_message = 'Một sự kiện chưa đồng bộ được. Agent sẽ thử lại.'
            else:
                with self.db.connect(write=True) as c:
                    c.executemany('DELETE FROM event_outbox WHERE idempotency_key=?',
                                  [(key,) for key in receipt['accepted'] + receipt['duplicates']])
        return error_message

    def sync(self, *, upload_events=True):
        with self.sync_lock:
            with self.db.connect() as c:
                identity = self.get(c, 'identity', {})
            hidden = self.gate and not self.gate.ready()
            if hidden:
                self.fail_stop()
            if not identity.get('device_id'):
                return
            try:
                if hidden or identity.get('needs_reenroll'):
                    self.poll_erasure_receipt(identity)
                    return
                credential=self.access_identity()
                if self.check_erasure(credential):  # Before any upload; requires fresh consent to pair again.
                    self.error='Dữ liệu đã xóa; cần phụ huynh ghép đôi và đồng ý lại.'
                    return
            except AgentError as error:
                self.error = str(error)
                if error.status == 401:
                    try:
                        self.poll_erasure_receipt(identity)
                    except AgentError as receipt_error:
                        self.error = str(receipt_error)
                return
            with self.db.connect(write=True) as connection:
                identity = self.get(connection, "identity", {})
                if not identity.get("device_id"):
                    return
                day = self.trusted_clock.day() if self.trusted_clock.anchor else today()
                start = (date.fromisoformat(day) - timedelta(days=89)).isoformat()
                connection.execute(
                    "UPDATE outbox SET status='expired' WHERE day<? AND status IN ('queued','pending')",
                    (day,),
                )
                usage = [
                    dict(row)
                    for row in connection.execute(
                        "SELECT day,seconds FROM usage WHERE day BETWEEN ? AND ?", (start, day)
                    )
                ]
                queued = [
                    dict(row)
                    for row in connection.execute(
                        "SELECT * FROM outbox WHERE status='queued'"
                    )
                ]
                clock_alerts = [
                    {'id': row['id'], 'ts': datetime.fromtimestamp(row['ts'], timezone.utc).isoformat()}
                    for row in connection.execute('SELECT id,ts FROM clock_alert_outbox ORDER BY ts LIMIT 100')
                ]
            try:
                identity = self.access_identity()
                queue_error = ""
                for row in queued:
                    payload = {
                        key: row[key]
                        for key in ("id", "day", "minutes", "reason", "kind", "app_id")
                    }
                    try:
                        result = self.http(
                            "/api/agent/requests", payload, identity["access_token"]
                        )
                    except AgentError as error:
                        queue_error = str(error)
                        break  # A rejected/rate-limited request must not block policy sync.
                    with self.db.connect(write=True) as connection:
                        connection.execute(
                            "UPDATE outbox SET status=? WHERE id=?",
                            (result["status"], row["id"]),
                        )
                state = self.snapshot()
                with self.db.connect() as connection:
                    clock_pending = bool(self.get(connection, "clock_anomaly_pending", False))
                clock_anomaly = bool(state["clock_warning"] or clock_pending)
                result = self.http(
                    "/api/agent/heartbeat",
                    {
                        "usage": usage,
                        "clock_alerts": clock_alerts,
                        "activity_state": state["activity_state"],
                        "idle_seconds": int(state["idle_seconds"])
                        if state["idle_seconds"] is not None
                        else None,
                        "control_ready": state["control"]["ready"],
                        "control_status": (("Đồng hồ máy lệch giờ đã xác thực. " if clock_anomaly else "")
                                           + state["control"]["status"])[:180],
                        "clock_anomaly": clock_anomaly,
                        "command_results": self.enforcer.results()
                        if self.enforcer
                        else [],
                        "dns_running": state["dns"]["running"],
                        "dns_port": state["dns"]["port"],
                        "dns_error": (state["dns"]["error"] or state.get('dns_warning',''))[:180],
                        "transparency": state["transparency"] or None,
                        "policy_version": self.get_policy_version(),
                        "client_time": datetime.now(timezone.utc).isoformat(),
                        **(self.apps.payload() if self.apps else {}),
                    },
                    identity["access_token"],
                )
                if clock_pending:
                    with self.db.connect(write=True) as connection:
                        self.put(connection, "clock_anomaly_pending", False)
                policy = result.get('policy')
                if policy is None and result.get('policy_version') != self.get_policy_version():
                    policy = self.http('/api/agent/policy', token=identity['access_token'], method='GET')
                if result.get('server_time'):
                    anchor = self.trusted_clock.update(result['server_time'])
                    with self.db.connect(write=True) as c:
                        self.put(c, 'clock_anchor', anchor)
                approved = 0
                policy_grant = False
                with self.lock, self.db.connect(write=True) as connection:
                    connection.executemany('DELETE FROM clock_alert_outbox WHERE id=?',
                                           [(key,) for key in result.get('clock_alert_receipts', [])])
                    if 'child_report' in result:
                        self.put(connection,'report_cache',result['child_report'])
                    if 'child_audit' in result:
                        self.put(connection,'audit_cache',result['child_audit'])
                    if policy is not None:
                        previous = self.get(connection, 'policy', {})
                        old_exceptions = previous.get('exceptions', {})
                        new_exceptions = policy.get('exceptions', {})
                        if previous.get('policy_id') and previous.get('policy_id') != policy.get('policy_id'):
                            old_bonus = previous.get('bonus_seconds', 0) if previous.get('day') == policy['day'] else 0
                            policy_grant = (
                                policy.get('bonus_seconds', 0) > old_bonus
                                or new_exceptions.get('break_until', 0) > old_exceptions.get('break_until', 0)
                                or (new_exceptions.get('suspend_day') == policy['day']
                                    and old_exceptions.get('suspend_day') != policy['day'])
                            )
                        self.accept_policy(connection, policy, identity)
                        if self.apps:
                            self.apps.reconcile(connection, policy)
                    # Reconcile monotonically with the server, including after an agent restart.
                    connection.execute(
                        """INSERT INTO usage VALUES(?,?) ON CONFLICT(day)
                        DO UPDATE SET seconds=MAX(usage.seconds,excluded.seconds)""",
                        (state['day'], result.get('used_seconds', policy['used_seconds'] if policy else 0)),
                    )
                    for row in result["requests"]:
                        old = connection.execute('SELECT status FROM outbox WHERE id=?',(row['id'],)).fetchone()
                        if old and row['status'] == 'approved' and old['status'] != 'approved':
                            approved += 1
                        connection.execute(
                            "UPDATE outbox SET status=?,feedback=? WHERE id=?",
                            (row["status"], row.get('feedback',''), row["id"]),
                        )
                    if not self.gate or self.gate.ready():
                        for _ in range(approved or int(policy_grant)):
                            self.store_event(connection, 'override_granted')
                self.last_sync, self.error = time.time(), queue_error
                with self.lock:
                    if self.enforcer:
                        self.enforcer.receive(result.get("commands", []))
                    if (
                        self.mode == "demo"
                        and self.snapshot()["remaining_seconds"] == 0
                    ):
                        self.active = False
                if upload_events:
                    self.error = self.upload_events(identity['access_token']) or queue_error
                return True
            except (AgentError, ValueError, KeyError) as error:
                self.error = str(error)
                if isinstance(error, AgentError) and error.status == 401:
                    with self.db.connect(write=True) as c:
                        identity = self.get(c, "identity", {})
                        identity["access_expires_at"] = 0
                        self.put(c, "identity", identity)
