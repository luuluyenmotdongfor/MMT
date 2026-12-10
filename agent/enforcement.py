"""Visible lock/app-close state machine with durable results and bounded retries.

This is a reversible user-session lab. A local 10-minute relief button and a
10-minute cooldown after any lock attempt prevent repeated lockout during testing.
It is not tamper-resistant enforcement.
"""
import math
import time
from uuid import uuid4
from shared.rules import allowed_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS local_commands (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL,
    expires REAL NOT NULL, detail TEXT NOT NULL, updated REAL NOT NULL,
    reported INTEGER NOT NULL DEFAULT 0
);
"""
TERMINAL = ("cancelled", "expired", "locked", "closed", "unconfirmed", "failed")
WARNING_SECONDS = 30
SCHEDULE_SECONDS = 2
QUOTA_GRACE_SECONDS = 60
RELIEF_SECONDS = 600


class Enforcer:
    def __init__(self, agent, notice, lock_action):
        self.agent, self.notice, self.lock_action = agent, notice, lock_action
        self.db = agent.db
        self.db.initialize(SCHEMA)
        self.pending = None
        self.last_step = None
        self.last_remaining = None
        self.warning_until = 0
        with self.db.connect(write=True) as connection:
            interrupted = connection.execute("SELECT 1 FROM local_commands WHERE status IN ('warning','requested') LIMIT 1").fetchone()
            connection.execute("""UPDATE local_commands SET status='cancelled',reported=0,
                detail='Agent đã khởi động lại; lệnh chờ được hủy.' WHERE status IN ('queued','warning')""")
            connection.execute("""UPDATE local_commands SET status='unconfirmed',reported=0,
                detail='Agent khởi động lại sau khi gửi yêu cầu tới Windows.' WHERE status='requested'""")
            self.pause_until = agent.get(connection, "control_pause_until", 0)
            self.cooldown_until = agent.get(connection, "control_cooldown_until", 0)
            if interrupted:
                self.cooldown_until = max(self.cooldown_until, time.time()+RELIEF_SECONDS)
                agent.put(connection, "control_cooldown_until", self.cooldown_until)

    def cancel_for_missing_tray(self):
        if self.pending and not self.pending.get('attempted'):
            self.set_status(self.pending['id'], 'cancelled', 'Tray biến mất; dừng ngay theo NT1.')
            self.pending = None
        self.notice.send({})

    def view(self):
        now = time.time()
        if self.pending and self.pending.get("attempted"):
            message = "Đã gửi yêu cầu tới Windows; chờ xác nhận, không thể thu hồi lần này."
        elif now < self.pause_until:
            message = f"Đang hoãn khóa máy/đóng ứng dụng · còn {math.ceil((self.pause_until-now)/60)} phút."
        elif not self.notice.ready:
            message = self.notice.error or "Cửa sổ thông báo chưa sẵn sàng."
        elif self.pending:
            message = "Đang hiện thông báo trước khi đóng ứng dụng." if self.pending["kind"] == "app" else "Đang hiện thông báo trước khi khóa."
        elif self.agent.activity_state not in ("active", "idle"):
            message = ("Phụ huynh đang tạm dừng tính giờ và thực thi tự động." if self.agent.activity_state == "parent_break"
                       else "Phiên Windows chưa sẵn sàng; hãy mở khóa và kiểm tra trạng thái đo.")
        elif now < self.cooldown_until:
            message = "Tạm nghỉ thực thi tự động 10 phút sau lần xử lý trước."
        else:
            message = "Sẵn sàng · nhắc 30 giây trước khi khóa máy hoặc đóng ứng dụng."
        pending = self.pending
        countdown = max(0, math.ceil(pending["deadline"]-time.monotonic())) if pending and pending.get("deadline") and not pending.get("attempted") else None
        return {"ready": bool(self.notice.ready and now >= self.pause_until and not pending
                              and self.agent.activity_state in ("active", "idle")), "status": message[:180],
                "countdown": countdown, "pause_until": self.pause_until,
                "cooldown_until": self.cooldown_until, "reason": pending["kind"] if pending else None}

    def set_status(self, command_id, status, detail):
        with self.db.connect(write=True) as connection:
            connection.execute("UPDATE local_commands SET status=?,detail=?,updated=?,reported=0 WHERE id=?",
                               (status, detail[:180], time.time(), command_id))

    def receive(self, commands):
        with self.agent.lock:
            for command in commands:
                with self.db.connect(write=True) as connection:
                    row = connection.execute("SELECT * FROM local_commands WHERE id=?", (command["id"],)).fetchone()
                    settled_without_action = (row and row["status"] in ("cancelled", "failed", "expired")
                                              and command["status"] in ("cancelled", "failed", "expired"))
                    if row and (row["status"] == command["status"] or settled_without_action):
                        connection.execute("UPDATE local_commands SET reported=1 WHERE id=?", (command["id"],))
                    if not row and command["status"] in ("queued", "warning"):
                        connection.execute("INSERT INTO local_commands(id,kind,status,expires,detail,updated) VALUES(?,?,?,?,?,?)",
                            (command["id"], "remote", "queued", command["expires"], "", time.time()))
                if command["status"] in ("cancel_requested", "expired", "cancelled"):
                    if row and row["status"] in ("queued", "warning"):
                        status = "expired" if command["status"] == "expired" else "cancelled"
                        self.set_status(command["id"], status, "Đã ngừng lệnh trước khi gọi Windows.")
                        if self.pending and self.pending["id"] == command["id"]:
                            self.pending = None
                            self.notice.send({})
                    elif not row and command["status"] == "cancel_requested":
                        with self.db.connect(write=True) as connection:
                            connection.execute("INSERT INTO local_commands(id,kind,status,expires,detail,updated) VALUES(?,?,?,?,?,?)",
                                (command["id"], "remote", "cancelled", command["expires"], "Hủy trước khi nhận lệnh.", time.time()))

    def results(self):
        with self.db.connect() as connection:
            return [dict(row) for row in connection.execute("""SELECT id,status,detail FROM local_commands
                WHERE kind='remote' AND reported=0 AND status!='queued' ORDER BY updated LIMIT 20""")]

    def history(self):
        with self.db.connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT kind,status,detail,updated FROM local_commands ORDER BY updated DESC LIMIT 10")]

    def defer(self):
        with self.agent.lock:
            self.pause_until = time.time()+RELIEF_SECONDS
            with self.db.connect(write=True) as connection:
                self.agent.put(connection, "control_pause_until", self.pause_until)
                connection.execute("""UPDATE local_commands SET status='cancelled',reported=0,
                    detail='Đã hoãn thực thi 10 phút trên máy con.',updated=? WHERE status IN ('queued','warning')""", (time.time(),))
            if self.pending and not self.pending.get("attempted"):
                self.pending = None
            self.notice.send({})

    def urgent(self, command):
        """Bounded emergency path: bypass the normal 30-second warning."""
        if command.get('action') != 'lock' or not self.notice.ready or (self.agent.gate and not self.agent.gate.ready()):
            return False
        command_id = command.get('id')
        try:
            from uuid import UUID
            UUID(command_id)
            with self.agent.lock:
                with self.db.connect(write=True) as c:
                    row = c.execute('SELECT status FROM local_commands WHERE id=?', (command_id,)).fetchone()
                    if row and row['status'] not in ('queued', 'warning'):
                        return row['status'] in ('requested', 'locked')
                    if self.pending and self.pending.get('attempted'):
                        return False
                    c.execute('''INSERT INTO local_commands(id,kind,status,expires,detail,updated)
                        VALUES(?, 'remote', 'requested', ?, ?, ?)
                        ON CONFLICT(id) DO UPDATE SET status='requested', reported=0,
                        detail=excluded.detail, updated=excluded.updated''',
                        (command_id, time.time()+10, 'Lệnh khẩn từ phụ huynh.', time.time()))
                if self.pending and self.pending['id'] != command_id:
                    self.finish('cancelled', 'Lệnh khóa ngay thay thế cảnh báo đang chờ.')
                self.pending = {'id': command_id, 'kind': 'remote', 'attempted': True,
                                'attempted_at': time.monotonic(), 'deadline': None}
                try:
                    self.notice.send({'id':command_id,'title':'Phụ huynh khóa máy ngay',
                                      'description':'Bố mẹ đặt luật này. Em hãy đăng nhập lại khi được cho phép.',
                                      'actor':'Phụ huynh'})
                    self.lock_action()
                except OSError as error:
                    self.finish('failed', str(error), cooldown=True)
                    return False
                return True
        except (TypeError, ValueError, AttributeError):
            return False

    def finish(self, status, detail, cooldown=False):
        if status == 'closed':
            self.agent.add_event('blocked_app',self.pending['target']['name'])
        self.set_status(self.pending["id"], status, detail)
        self.pending = None
        self.notice.send({})
        if cooldown:
            self.cooldown_until = time.time()+RELIEF_SECONDS
            with self.db.connect(write=True) as connection:
                self.agent.put(connection, "control_cooldown_until", self.cooldown_until)

    def step(self):
        with self.agent.lock:
            self._step()

    def _step(self):
        if getattr(self.agent, 'gate', None) and not self.agent.gate.ready():
            self.cancel_for_missing_tray()
            return
        now, mono = time.time(), time.monotonic()
        gap = self.last_step is not None and not 0 <= mono-self.last_step <= 3
        self.last_step = mono
        for event in self.notice.poll_events():
            if self.pending and event.get("id") == self.pending["id"]:
                self.defer()
            elif event.get('event') == 'web_report':
                from shared.events import domain_subject
                try:
                    domain = ('nội bộ' if event['subject'] == 'trang nội bộ' else domain_subject(event['subject']))
                    self.agent.add_request(1, f'Em nghĩ trang {domain} bị chặn nhầm.', kind='web')
                except (ValueError, KeyError):
                    pass
        state = self.agent.snapshot()
        bridge = getattr(self.agent, 'bridge', None)
        if bridge:
            bridge.set_remaining(state['remaining_seconds'] if state['paired'] else None)
        if self.pending and self.pending.get("attempted"):
            if self.pending["kind"] == "app":
                try:
                    alive = self.agent.apps.provider.alive(self.pending["target"])
                except OSError as error:
                    self.finish("unconfirmed", str(error), cooldown=True)
                    return
                if not alive:
                    self.finish("closed", "Đã xác nhận tiến trình ứng dụng kết thúc.")
                elif mono-self.pending["attempted_at"] >= 10:
                    self.finish("unconfirmed", "Chưa xác nhận được ứng dụng đã đóng.", cooldown=True)
            elif state["activity_state"] == "locked":
                self.finish("locked", "Đã quan sát phiên Windows ở trạng thái khóa.")
            elif mono-self.pending["attempted_at"] >= 10:
                self.finish("unconfirmed", "Windows đã nhận yêu cầu nhưng chưa xác nhận trạng thái khóa.")
            self.notice.send({})
            return
        if self.pending:
            p = self.pending
            if p["expires"] <= now:
                self.finish("expired", "Lệnh đã hết hạn trước khi thực hiện.")
                return
            if p["kind"] == "remote" and not state["online"]:
                self.finish("cancelled", "Mất server khi đang chờ; hủy lệnh từ xa.")
                return
            if state.get("break_until"):
                self.finish("cancelled", "Phụ huynh tạm dừng tính giờ và thực thi tự động.")
                return
            if p["kind"] == "quota" and (state["remaining_seconds"] > 0 or not state["lock_on_limit"] or p["day"] != state["day"] or state.get("quota_suspended")):
                self.finish("cancelled", "Hạn mức đã thay đổi hoặc bắt đầu ngày mới.")
                return
            if p["kind"] == "schedule" and allowed_now(state["schedule_policy"], self.agent.trusted_clock.local_datetime() if self.agent.trusted_clock.anchor else None):
                self.finish("cancelled", "Đã vào khung giờ được phép hoặc lịch đã tắt.")
                return
            if p["kind"] == "app":
                try:
                    still_restricted = self.agent.apps.still_restricted(p["target"])
                except OSError as error:
                    self.finish("failed", str(error), cooldown=True)
                    return
                if not still_restricted:
                    self.finish("cancelled", "Ứng dụng đã đóng hoặc quy tắc không còn hạn chế.")
                    return
            if state["activity_state"] == "locked":
                self.finish("cancelled", "Màn hình đã được khóa trước khi thực hiện lệnh.", cooldown=True)
                return
            if gap or state["activity_state"] not in ("active", "idle"):
                self.finish("cancelled", "Phiên Windows gián đoạn; không thực hiện lệnh cũ.", cooldown=True)
                return
            if not self.notice.ready:
                self.finish("failed", "Không có cửa sổ thông báo; ngừng thực hiện lệnh.", cooldown=True)
                return
            if self.notice.acknowledged(p["id"]):
                if p["deadline"] is None:
                    p["deadline"] = mono+({'schedule': SCHEDULE_SECONDS, 'quota': QUOTA_GRACE_SECONDS}.get(p['kind'], WARNING_SECONDS))
                elif mono >= p["deadline"]:
                    # Persist BEFORE native action: never repeat a possibly applied action
                    # after a lost network reply or a process crash.
                    self.set_status(p["id"], "requested", "Đã gửi yêu cầu tới Windows; chờ xác nhận.")
                    if p["kind"] != "app":
                        self.cooldown_until = now+RELIEF_SECONDS
                        with self.db.connect(write=True) as connection:
                            self.agent.put(connection, "control_cooldown_until", self.cooldown_until)
                    p["attempted"], p["attempted_at"] = True, mono
                    self.notice.send({})
                    try:
                        if p["kind"] == "app":
                            self.agent.apps.provider.close(p["target"])
                        else:
                            self.lock_action()
                    except OSError as error:
                        self.finish("failed", str(error), cooldown=True)
                    return
            elif p["deadline"] is not None:
                self.finish("failed", "Cửa sổ cảnh báo không còn hiển thị; ngừng thực hiện lệnh.", cooldown=True)
                return
            elif mono-p["started"] > 5:
                self.finish("failed", "Không xác nhận được cửa sổ cảnh báo.", cooldown=True)
                return
            self.show_pending()
            return
        self.quota_warning(state, mono)
        if mono >= self.warning_until:
            self.notice.send({})
        with self.db.connect() as connection:
            queued = connection.execute("SELECT * FROM local_commands WHERE status='queued' ORDER BY updated LIMIT 1").fetchone()
        if queued:
            if queued["expires"] <= now:
                self.set_status(queued["id"], "expired", "Lệnh đã hết hạn.")
                return
            if now < self.pause_until or not self.notice.ready or not state["online"] or state["activity_state"] not in ("active", "idle"):
                self.set_status(queued["id"], "cancelled", "Máy đang hoãn, chưa sẵn sàng hoặc không còn kết nối.")
                return
            self.begin(dict(queued), state, mono)
        elif (state["paired"] and
              now >= max(self.pause_until, self.cooldown_until) and self.notice.ready and
              state["activity_state"] == "active"):
            violation = self.restriction(state)
            if not violation:
                return
            command = {"id": str(uuid4()), "expires": now+120, **violation}
            with self.db.connect(write=True) as connection:
                connection.execute("INSERT INTO local_commands(id,kind,status,expires,detail,updated) VALUES(?,?,?,?,?,?)",
                    (command["id"], command["kind"], "queued", command["expires"], "", now))
            self.begin(command, state, mono)

    def restriction(self, state):
        if state.get("break_until"):
            return None
        if state["lock_on_limit"] and not state["remaining_seconds"] and not state.get("quota_suspended"):
            return {"kind": "quota"}
        if not allowed_now(state["schedule_policy"], self.agent.trusted_clock.local_datetime() if self.agent.trusted_clock.anchor else None):
            return {"kind": "schedule"}
        return self.agent.apps.next_violation() if self.agent.apps else None

    def quota_warning(self, state, mono):
        if not state.get('paired') or not state.get('lock_on_limit') or state.get('quota_suspended'):
            return
        remaining = state['remaining_seconds']
        previous = self.last_remaining
        self.last_remaining = remaining
        for threshold in (60, 300, 600):
            crossed = previous is not None and previous > threshold >= remaining
            if remaining > 0 and (crossed or (previous is None and remaining == threshold)):
                self.warning_until = mono + 5
                self.notice.send({'id': f'quota-warning-{state["day"]}-{threshold}',
                    'title': f'Còn {math.ceil(remaining/60)} phút dùng máy',
                    'description': 'Bố mẹ đặt thời gian dùng máy. Em hãy lưu bài; có thể xin thêm giờ.',
                    'actor': 'Phụ huynh'})
                self.agent.add_event('quota_warning')
                break

    def begin(self, command, state, mono):
        self.pending = {"id": command["id"], "kind": command["kind"], "expires": command["expires"],
                        "deadline": None, "started": mono, "day": state["day"],
                        "target": command.get("target"), "reason": command.get("reason", ""),
                        'actor': command.get('actor', 'Phụ huynh')}
        duration = {'schedule': SCHEDULE_SECONDS, 'quota': QUOTA_GRACE_SECONDS}.get(command['kind'], WARNING_SECONDS)
        detail = f'Nhắc {duration} giây trước khi đóng '+command['target']['name'] if command['kind'] == 'app' else f'Đang nhắc lưu bài trước khi khóa {duration} giây.'
        self.set_status(command["id"], "warning", detail)
        self.show_pending()

    def show_pending(self):
        p = self.pending
        seconds = max(0, math.ceil(p["deadline"]-time.monotonic())) if p["deadline"] is not None else {'schedule': SCHEDULE_SECONDS, 'quota': QUOTA_GRACE_SECONDS}.get(p['kind'], WARNING_SECONDS)
        title = {"quota": "Đã hết hạn mức dùng máy hôm nay", "schedule": "Ngoài khung giờ dùng máy",
                 "remote": "Phụ huynh muốn con nghỉ dùng máy"}.get(p["kind"], "Ứng dụng cần tạm nghỉ")
        payload = {"id": p["id"], "title": title, "seconds": seconds,
                   'description': f'Luật do {p.get("actor", "Phụ huynh")} đặt. Hãy lưu bài trước khi khóa.',
                   'actor': p.get('actor','Phụ huynh')}
        if p["kind"] == "app":
            name = p["target"]["name"]
            payload.update(title="Sắp đóng "+(name[:60]+"…" if len(name) > 60 else name), action="Đóng ứng dụng",
                           description=p["reason"]+f' Luật do {p.get("actor", "Phụ huynh")} đặt. Hãy lưu bài ngay; thay đổi chưa lưu có thể mất.')
        self.notice.send(payload)
