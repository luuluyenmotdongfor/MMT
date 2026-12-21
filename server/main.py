"""Parent API, enrollment, heartbeat, quota and separate Windows/demo reports."""

from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
import json
import os
import time
import asyncio
import sqlite3

from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from shared.common import ROOT, digest, today
from server import __version__
from server import control
from server import apps
from shared.rules import AppRule, Schedule
from shared.web import WebPolicy
from shared.family import FamilyPolicy, Preset, RequestDetails
from server import family
from shared.retention import cleanup, loop as retention_loop
from server.database import create_database
from server.security import RateLimit
from server.push import PushHub, serve as serve_push
from shared.crypto import encrypt
from shared.events import app_name
from server.audit import child_entries, context as audit_context, decode as decode_audit
from server.security_routes import router as security_router
from server.security_routes import children as parent_children
from server.erasure import require_ack
from server import reports

COOKIE = "mmt_parent"
limiter = RateLimit()


@asynccontextmanager
async def lifespan(app):
    app.state.db = create_database()
    cleanup(app.state.db, "server")
    app.state.push = PushHub()
    task = asyncio.create_task(retention_loop(app.state.db, "server"))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


app = FastAPI(title="MMT - Đồng Hành", version=__version__, lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    + [
        h.strip()
        for h in os.getenv("MMT_ALLOWED_HOSTS", "").split(",")
        if h.strip() and h.strip() != "*"
    ],
)
app.mount("/assets", StaticFiles(directory=ROOT / "dashboard"), name="assets")
app.include_router(security_router)


@app.middleware("http")
async def browser_headers(request, call_next):
    ctx = {
        "actor": "anonymous",
        "role": "anonymous",
        "ip": request.client.host,
        "owner_id": None,
    }
    with request.app.state.db.connect() as c:
        user = c.execute(
            "SELECT u.id,u.role,u.owner_id FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>? AND u.enabled=1",
            (digest(request.cookies.get(COOKIE, "")), time.time()),
        ).fetchone()
        if user:
            ctx.update(actor=user["id"], role=user["role"], owner_id=user["owner_id"])
        elif request.headers.get("authorization", "").lower().startswith("bearer "):
            dev = access_device(c, request.headers["authorization"][7:])
            if dev:
                ctx.update(actor=dev["id"], role="device", owner_id=dev["owner_id"])
    context_token = audit_context.set(ctx)
    try:
        if request.url.path.startswith('/api/'):
            actor = ctx['actor'] if ctx['role'] != 'anonymous' else request.client.host
            group = 'reports' if request.url.path.startswith('/api/reports/') else ctx['role']
            try:
                limiter.check((group, actor), maximum=120 if group in ('reports', 'anonymous') else 600)
            except HTTPException as error:
                response = JSONResponse({'detail': error.detail}, status_code=error.status_code,
                                        headers={'Retry-After': '60'})
            else:
                response = await call_next(request)
        else:
            response = await call_next(request)
    finally:
        audit_context.reset(context_token)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if (
        request.method in ("POST", "PUT", "DELETE")
        and request.url.path.startswith("/api/parent/")
        and response.status_code < 300
    ):
        request.app.state.push.notify()
    return response


@app.websocket("/ws/agent")
async def agent_socket(websocket: WebSocket):
    # Native agents authenticate in a header; never accept tokens in URLs/cookies.
    scheme, _, token = websocket.headers.get("authorization", "").partition(" ")
    with websocket.app.state.db.connect() as connection:
        row = access_device(connection, token)
    if scheme.lower() != "bearer" or not row or websocket.headers.get("origin"):
        await websocket.close(code=1008)
        return

    def authorized():
        with websocket.app.state.db.connect() as c:
            return access_device(c, token) is not None

    def on_ack(command_id, ok):
        with websocket.app.state.db.connect(write=True) as c:
            control.acknowledge_urgent(c, row['id'], command_id, ok)

    await serve_push(websocket, row["id"], websocket.app.state.push, authorized, on_ack)


def db(request: Request):
    return request.app.state.db


from server.access import parent, device, access_device, own_device


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Policy(Body):
    daily_minutes: int | None = Field(default=None, ge=1, le=1440, strict=True)
    weekday_minutes: int | None = Field(default=None, ge=1, le=1440, strict=True)
    weekend_minutes: int | None = Field(default=None, ge=1, le=1440, strict=True)

    @model_validator(mode='after')
    def at_least_one(self):
        if all(value is None for value in (self.daily_minutes,self.weekday_minutes,self.weekend_minutes)):
            raise ValueError('Cần hạn mức ngày thường/cuối tuần hoặc hạn mức chung.')
        return self


class Usage(Body):
    day: date
    seconds: int = Field(ge=0, le=86400, strict=True)


class ControlPolicy(Body):
    lock_on_limit: bool = Field(strict=True)


class LockCommand(Body):
    id: UUID


class UrgentCommand(LockCommand):
    action: Literal['lock', 'unlock', 'add_time']


class ExceptionCommand(LockCommand):
    action: Literal["break", "suspend", "resume"]


class Transparency(Body):
    version: Literal["0.6"] = "0.6"
    acknowledged: bool = Field(strict=True)
    at: float = Field(ge=0, le=4102444800)


class CommandResult(Body):
    id: UUID
    status: Literal[
        "warning",
        "cancelled",
        "expired",
        "requested",
        "locked",
        "unconfirmed",
        "failed",
    ]
    detail: str = Field(max_length=180)


class Application(Body):
    app_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    name: str = Field(min_length=1, max_length=260)
    protected_reason: str = Field(default="", max_length=200)

    @field_validator("name")
    @classmethod
    def name_only(cls, value):
        return app_name(value)


class AppUsage(Usage):
    app_id: str = Field(pattern=r"^[0-9a-f]{64}$")


class ClockAlert(Body):
    id: UUID
    ts: AwareDatetime


class Heartbeat(Body):
    policy_version: int | None = Field(default=None, ge=0, strict=True)
    client_time: datetime | None = None
    clock_alerts: list[ClockAlert] = Field(default_factory=list, max_length=100)
    clock_anomaly: bool = Field(default=False, strict=True)
    usage: list[Usage] = Field(default_factory=list, max_length=90)
    activity_state: Literal[
        "unknown",
        "demo_running",
        "demo_paused",
        "active",
        "idle",
        "locked",
        "disconnected",
        "sensor_error",
        "starting",
        "unsupported",
        "resuming",
        "awaiting_pair",
        "parent_break",
    ] = "unknown"
    idle_seconds: int | None = Field(default=None, ge=0, le=4294968, strict=True)
    control_ready: bool = False
    control_status: str = Field(default="Agent chưa hỗ trợ điều khiển.", max_length=180)
    command_results: list[CommandResult] = Field(default_factory=list, max_length=20)
    applications: list[Application] = Field(default_factory=list, max_length=100)
    app_usage: list[AppUsage] = Field(default_factory=list, max_length=9000)
    dns_running: bool = Field(default=False, strict=True)
    dns_port: int = Field(default=53, ge=0, le=65535, strict=True)
    dns_error: str = Field(default="", max_length=180)
    transparency: Transparency | None = None


class TimeRequest(RequestDetails):
    id: UUID
    day: date


class Decision(Body):
    approved: bool = Field(strict=True)
    feedback: str = Field(default='', max_length=500)


def valid_day(day):
    current = date.fromisoformat(today())
    if not current - timedelta(days=89) <= day <= current:
        raise HTTPException(
            422, "Ngày phải nằm trong 90 ngày gần đây và không ở tương lai."
        )


from server.policies import policy_snapshot, bump, read_text


def expire_requests(connection):
    connection.execute(
        "UPDATE requests SET status='expired',decided=? WHERE status='pending' AND day<?",
        (time.time(), today()),
    )


@app.get("/", tags=["System"])
def index():
    return {
        "project": "MMT - Parental Control",
        "milestone": "2.1 - Data, ownership and security foundation",
        "version": __version__,
        "health_url": "/health",
        "docs_url": "/docs",
        "dashboard_url": "/dashboard",
    }


@app.get("/health", tags=["System"])
def health():
    return {
        "status": "ok",
        "service": "mmt-server",
        "version": __version__,
        "time_utc": datetime.now(timezone.utc),
    }


templates = Jinja2Templates(directory=ROOT / "dashboard")


@app.get("/dashboard", include_in_schema=False)
def dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="parent.html")


@app.get("/dashboard/child-options", include_in_schema=False)
def child_options(request: Request, user=Depends(parent)):
    items = parent_children(request, user)["items"]
    return templates.TemplateResponse(
        request=request, name="child_options.html", context={"children": items},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/parent/overview", tags=["Parent"])
def overview(request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        expire_requests(connection)
        control.expire(connection)
        commands = [
            dict(row)
            for row in connection.execute(
                "SELECT c.*,d.name FROM commands c JOIN devices d ON d.id=c.device_id WHERE d.owner_id=? ORDER BY c.created DESC LIMIT 50",
                (session["id"],),
            )
        ]
        applications = apps.inventory(connection, session["id"])
        active_children = parent_children(request, session)["items"]
        active_child_ids = {c["id"] for c in active_children}
        devices = []
        for row in connection.execute(
            """SELECT id,child_id,last_seen,created FROM devices
            WHERE owner_id=?
              AND revoked_at IS NULL
              AND id NOT IN (SELECT device_id FROM erase_jobs)
              AND child_id NOT IN (SELECT child_id FROM erased_children)
            ORDER BY created""",
            (session["id"],),
        ):
            if row["child_id"] not in active_child_ids:
                continue
            snapshot = policy_snapshot(connection, row["id"], session["id"])
            snapshot.update(
                offline_expired=bool(
                    row["last_seen"] and time.time() - row["last_seen"] >= 72 * 3600
                ),
                last_seen=row["last_seen"],
                online=bool(row["last_seen"] and time.time() - row["last_seen"] < 125),
            )
            devices.append(snapshot)
        requests = [
            dict(row)
            for row in connection.execute(
                "SELECT r.*,d.name FROM requests r JOIN devices d ON d.id=r.device_id WHERE d.owner_id=? ORDER BY r.created DESC LIMIT 100",
                (session["id"],),
            )
        ]
        start = (date.fromisoformat(today()) - timedelta(days=6)).isoformat()
        totals = {
            (row["day"], row["measurement_mode"]): row["seconds"]
            for row in connection.execute(
                """SELECT u.day,d.measurement_mode,SUM(u.seconds) AS seconds FROM usage u
               JOIN devices d ON d.id=u.device_id WHERE u.day>=? AND d.owner_id=? GROUP BY u.day,d.measurement_mode""",
                (start, session["id"]),
            )
        }
    for r in commands + requests:
        r["name"] = read_text(r["name"], f"devices:{r['device_id']}:name")
        if "reason" in r:
            r["reason"] = read_text(r["reason"], f"requests:{r['id']}:reason")
            r['feedback'] = read_text(r['feedback'], f"requests:{r['id']}:feedback") if r.get('feedback') else ''
    week = []
    for i in range(7):
        day = (date.fromisoformat(start) + timedelta(days=i)).isoformat()
        real, demo = totals.get((day, "windows"), 0), totals.get((day, "demo"), 0)
        week.append(
            {
                "day": day,
                "seconds": real + demo,
                "windows_seconds": real,
                "demo_seconds": demo,
            }
        )
    return {
        "day": today(),
        "children": active_children,
        "devices": devices,
        "requests": requests,
        "week": week,
        "commands": commands,
        "applications": applications,
    }


@app.get("/api/parent/audit", tags=["Parent"])
def audit_history(
    request: Request,
    session=Depends(parent),
    offset: int = Query(default=0, ge=0, le=100000),
    limit: int = Query(default=20, ge=1, le=100),
    device_id: str | None = None,
):
    where, values = "WHERE a.owner_id=?", [session["id"]]
    if device_id:
        where += " AND a.device_id=?"
        values.append(device_id)
    with db(request).connect() as connection:
        if device_id:
            own_device(connection, device_id, session["id"])
        total = connection.execute(
            f"SELECT COUNT(*) FROM audit_logs a {where}", values
        ).fetchone()[0]
        items = [
            decode_audit(r)
            for r in connection.execute(
                f"""SELECT a.*, u.username AS actor_name FROM audit_logs a
                LEFT JOIN users u ON u.id=a.actor AND u.owner_id=a.owner_id
                {where} ORDER BY a.id DESC LIMIT ? OFFSET ?""",
                (*values, limit, offset),
            )
        ]
    return {"items": items, "total": total, "offset": offset, "limit": limit}


def update_policy_field(
    connection, device_id, owner_id, column, value, action, windows=False
):
    if column not in (
        "schedule_policy",
        "web_policy",
        "lock_on_limit",
        "daily_seconds",
        "weekday_seconds",
        "weekend_seconds",
    ):
        raise ValueError("Unsupported policy field")
    row = own_device(connection, device_id, owner_id)
    if windows and row["measurement_mode"] != "windows":
        raise HTTPException(409, "Cần thiết bị Windows.")
    connection.execute(
        f"UPDATE devices SET {column}=? WHERE id=? AND owner_id=?",
        (value, device_id, owner_id),
    )
    bump(connection, device_id, owner_id)
    control.audit(
        connection,
        device_id,
        action,
        old_value={column: row[column]},
        new_value={column: value},
    )


@app.put("/api/parent/devices/{device_id}/schedule", tags=["Parent"])
def set_schedule(
    device_id: str, body: Schedule, request: Request, session=Depends(parent)
):
    with db(request).connect(write=True) as connection:
        update_policy_field(
            connection,
            device_id,
            session["id"],
            "schedule_policy",
            body.model_dump_json(exclude_none=True),
            "schedule_changed",
            True,
        )
    return body.model_dump(exclude_none=True)


@app.put("/api/parent/devices/{device_id}/apps/{app_id}", tags=["Parent"])
def set_app_rule(
    device_id: str,
    app_id: str,
    body: AppRule,
    request: Request,
    session=Depends(parent),
):
    with db(request).connect(write=True) as connection:
        result = apps.set_rule(connection, device_id, app_id, body, session["id"])
        bump(connection, device_id, session["id"])
        return result


@app.put("/api/parent/devices/{device_id}/web-policy", tags=["Parent"])
def set_web_policy(
    device_id: str, body: WebPolicy, request: Request, session=Depends(parent)
):
    payload = body.model_dump()
    payload['actor'] = session['username']
    with db(request).connect(write=True) as connection:
        update_policy_field(
            connection,
            device_id,
            session["id"],
            "web_policy",
            json.dumps(payload),
            "web_policy",
            True,
        )
    return body.model_dump()


@app.put("/api/parent/devices/{device_id}/control-policy", tags=["Parent"])
def set_control_policy(
    device_id: str, body: ControlPolicy, request: Request, session=Depends(parent)
):
    with db(request).connect(write=True) as connection:
        update_policy_field(
            connection,
            device_id,
            session["id"],
            "lock_on_limit",
            int(body.lock_on_limit),
            "lock_on_limit",
            True,
        )
        return policy_snapshot(connection, device_id, session["id"])


@app.put("/api/parent/devices/{device_id}/family", tags=["Parent"])
def set_family(
    device_id: str, body: FamilyPolicy, request: Request, session=Depends(parent)
):
    with db(request).connect(write=True) as connection:
        return family.set_family(connection, device_id, body, session["id"])


@app.post("/api/parent/devices/{device_id}/preset", tags=["Parent"])
def apply_preset(
    device_id: str, body: Preset, request: Request, session=Depends(parent)
):
    with db(request).connect(write=True) as connection:
        return family.apply_preset(connection, device_id, body.age_band, session["id"])


@app.post("/api/parent/devices/{device_id}/exceptions", tags=["Parent"])
def set_exception(
    device_id: str, body: ExceptionCommand, request: Request, session=Depends(parent)
):
    with db(request).connect(write=True) as connection:
        return family.exception(
            connection, device_id, str(body.id), body.action, session["id"]
        )


@app.post("/api/parent/devices/{device_id}/commands", tags=["Parent"])
def lock_command(
    device_id: str, body: LockCommand, request: Request, session=Depends(parent)
):
    with db(request).connect(write=True) as connection:
        return control.create(connection, device_id, str(body.id), session["id"])


@app.post('/api/parent/devices/{device_id}/urgent', tags=['Parent'])
def urgent_command(device_id: str, body: UrgentCommand, request: Request, session=Depends(parent)):
    hub = request.app.state.push
    with db(request).connect(write=True) as connection:
        row = own_device(connection, device_id, session['id'])
        old = connection.execute('SELECT action,status FROM commands WHERE id=? AND device_id=?',
                                 (str(body.id),device_id)).fetchone()
        if old:
            if old['action'] != body.action:
                raise HTTPException(409, 'Mã lệnh đã dùng cho hành động khác.')
            return {'id':str(body.id),'action':old['action'],'status':old['status']}
        if not hub.events.get(device_id):
            raise HTTPException(409, 'Thiết bị chưa kết nối WebSocket để nhận lệnh khẩn.')
        if row['measurement_mode'] != 'windows' or not row['last_seen'] or time.time()-row['last_seen']>125:
            raise HTTPException(409, 'Tray hoặc thiết bị Windows chưa trực tuyến.')
        now=time.time()
        connection.execute("INSERT INTO commands(id,device_id,status,created,expires,updated,detail,action) VALUES(?,?,?,?,?,?,?,?)",
                           (str(body.id),device_id,'queued',now,now+10,now,'Chờ xác nhận WebSocket.',body.action))
        before = {'status': 'absent'}
        after = {'command_id': str(body.id), 'action': body.action, 'status': 'queued'}
        if body.action == 'add_time':
            day = today()
            allowance = connection.execute('SELECT seconds FROM allowances WHERE device_id=? AND day=?',
                                           (device_id, day)).fetchone()
            before['bonus_seconds'] = allowance['seconds'] if allowance else 0
            after['bonus_seconds'] = min(86400, before['bonus_seconds'] + 900)
            connection.execute('INSERT INTO allowances VALUES(?,?,?) ON CONFLICT(device_id,day) DO UPDATE SET seconds=MIN(86400,allowances.seconds+900)',
                               (device_id,day,900))
            bump(connection,device_id,session['id'])
        elif body.action == 'unlock':
            existing=json.loads(row['exception_policy'])
            before['break_until'] = existing.get('break_until', 0)
            after['break_until'] = now + 900
            existing['break_until']=after['break_until']
            existing['day']=today()
            connection.execute('UPDATE devices SET exception_policy=? WHERE id=? AND owner_id=?',
                               (json.dumps(existing),device_id,session['id']))
            bump(connection,device_id,session['id'])
        control.audit(connection, device_id, 'urgent_'+body.action, old_value=before, new_value=after)
    if not hub.urgent(device_id,{'id':str(body.id),'action':body.action}):
        raise HTTPException(409,'WebSocket vừa ngắt; lệnh được lưu để kiểm tra lại.')
    return {'id':str(body.id),'action':body.action,'status':'queued'}


@app.post("/api/parent/commands/{command_id}/cancel", tags=["Parent"])
def cancel_command(command_id: str, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        return control.cancel(connection, command_id, session["id"])


@app.put("/api/parent/devices/{device_id}/policy", tags=["Parent"])
def set_policy(device_id: str, body: Policy, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        row = own_device(connection, device_id, session['id'])
        weekday = (body.weekday_minutes or body.daily_minutes) * 60 if (body.weekday_minutes or body.daily_minutes) else row['weekday_seconds']
        weekend = (body.weekend_minutes or body.daily_minutes) * 60 if (body.weekend_minutes or body.daily_minutes) else row['weekend_seconds']
        connection.execute('UPDATE devices SET daily_seconds=?,weekday_seconds=?,weekend_seconds=? WHERE id=? AND owner_id=?',
                           (weekday,weekday,weekend,device_id,session['id']))
        bump(connection,device_id,session['id'])
        control.audit(connection,device_id,'daily_quota',
                      old_value={'daily_seconds':row['daily_seconds'],'weekday_seconds':row['weekday_seconds'],'weekend_seconds':row['weekend_seconds']},
                      new_value={'daily_seconds':weekday,'weekday_seconds':weekday,'weekend_seconds':weekend})
        return policy_snapshot(connection, device_id, session["id"])


@app.post("/api/parent/requests/{request_id}/decision", tags=["Parent"])
def decide(request_id: str, body: Decision, request: Request, session=Depends(parent)):
    status = "approved" if body.approved else "rejected"
    with db(request).connect(write=True) as connection:
        row = connection.execute(
            "SELECT r.* FROM requests r JOIN devices d ON d.id=r.device_id WHERE r.id=? AND d.owner_id=?",
            (request_id, session["id"]),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy yêu cầu.")
        if row["status"] == status:
            return {"status": status}
        if row["status"] != "pending" or row["day"] != today():
            raise HTTPException(409, "Yêu cầu đã được xử lý hoặc đã hết ngày.")
        connection.execute(
            "UPDATE requests SET status=?,decided=?,feedback=? WHERE id=? AND device_id IN (SELECT id FROM devices WHERE owner_id=?)",
            (status, time.time(), encrypt(body.feedback, f'requests:{request_id}:feedback') if body.feedback else None,
             request_id, session["id"]),
        )
        if body.approved and row["kind"] == "app":
            family.grant_app(connection, row)
        elif body.approved and row['kind'] == 'time':
            connection.execute(
                """INSERT INTO allowances VALUES(?,?,?) ON CONFLICT(device_id,day)
                DO UPDATE SET seconds=MIN(86400,allowances.seconds+excluded.seconds)""",
                (row["device_id"], row["day"], row["minutes"] * 60),
            )
        bump(connection, row["device_id"], session["id"])
        control.audit(
            connection,
            row["device_id"],
            "request_" + status,
            old_value={"status": row["status"], "request_id": request_id},
            new_value={"status": status, "request_id": request_id, "feedback": body.feedback},
        )
    return {"status": status}


@app.post("/api/agent/heartbeat", tags=["Agent"])
def heartbeat(body: Heartbeat, request: Request, agent=Depends(device)):
    if len({row.day for row in body.usage}) != len(body.usage):
        raise HTTPException(422, "Ngày sử dụng bị trùng.")
    for row in body.usage:
        valid_day(row.day)
    for row in body.app_usage:
        valid_day(row.day)
    if agent["measurement_mode"] != "windows" and (body.applications or body.app_usage):
        raise HTTPException(409, "Hồ sơ demo không gửi dữ liệu ứng dụng Windows.")
    with db(request).connect(write=True) as connection:
        require_ack(connection, agent['id'])
        clock_receipts = []
        for alert in body.clock_alerts:
            detected = alert.ts.timestamp()
            known = connection.execute('SELECT ts FROM clock_alert_receipts WHERE device_id=? AND id=?',
                                       (agent['id'], str(alert.id))).fetchone()
            if known and known['ts'] != detected:
                raise HTTPException(409, 'Mã cảnh báo đồng hồ đã được sử dụng.')
            if not known:
                connection.execute('INSERT INTO clock_alert_receipts VALUES(?,?,?,?)',
                                   (agent['id'], str(alert.id), detected, time.time()))
                control.audit(connection, agent['id'], 'clock_anomaly',
                              actor=agent['id'], role='device',
                              old_value=None, new_value={'detected_at': alert.ts.astimezone(timezone.utc).isoformat()})
            clock_receipts.append(str(alert.id))
        expire_requests(connection)
        apps.ingest(connection, agent["id"], body.applications, body.app_usage)
        if body.transparency is not None:
            encoded = body.transparency.model_dump_json()
            if json.loads(agent["transparency"]) != body.transparency.model_dump():
                connection.execute(
                    "UPDATE devices SET transparency=? WHERE id=?",
                    (encoded, agent["id"]),
                )
                control.audit(
                    connection,
                    agent["id"],
                    "transparency",
                    old_value=json.loads(agent["transparency"]),
                    new_value=body.transparency.model_dump(),
                )
        connection.execute(
            "UPDATE devices SET dns_status=? WHERE id=?",
            (
                json.dumps(
                    {
                        "running": body.dns_running,
                        "port": body.dns_port,
                        "error": body.dns_error,
                    }
                ),
                agent["id"],
            ),
        )
        control.accept_results(connection, agent["id"], body.command_results)
        control.expire(connection)
        for row in body.usage:
            connection.execute(
                """INSERT INTO usage VALUES(?,?,?) ON CONFLICT(device_id,day)
                DO UPDATE SET seconds=MAX(usage.seconds,excluded.seconds)""",
                (agent["id"], row.day.isoformat(), row.seconds),
            )
        now_ts = time.time()
        drift_seconds = round(body.client_time.timestamp() - now_ts) if body.client_time is not None else 0
        clock_tampered = bool(body.clock_anomaly or (body.client_time is not None and abs(drift_seconds) > 30))
        control_status = body.control_status
        if clock_tampered or body.clock_alerts:
            if "lệch giờ" not in control_status.lower():
                control_status = ("Đồng hồ máy lệch giờ đã xác thực. " + control_status)[:180]
        if clock_tampered and not body.clock_alerts:
            last_clock = connection.execute(
                "SELECT timestamp FROM audit_logs WHERE device_id=? AND action='clock_tampered' ORDER BY id DESC LIMIT 1",
                (agent["id"],),
            ).fetchone()
            if not last_clock or now_ts - last_clock["timestamp"] >= 600:
                source = (
                    "agent_and_server"
                    if (body.clock_anomaly and body.client_time is not None and abs(drift_seconds) > 30)
                    else ("agent" if body.clock_anomaly else "server_heartbeat")
                )
                control.audit(
                    connection,
                    agent["id"],
                    "clock_tampered",
                    "Phát hiện đồng hồ hệ thống lệch so với giờ máy chủ.",
                    old_value={"drift_seconds": 0},
                    new_value={"drift_seconds": drift_seconds, "source": source},
                    actor=agent["id"],
                    role="device",
                )
        connection.execute(
            """UPDATE devices SET last_seen=?,activity_state=?,idle_seconds=?,control_ready=?,control_status=?
            WHERE id=?""",
            (
                now_ts,
                body.activity_state,
                body.idle_seconds,
                body.control_ready and agent["measurement_mode"] == "windows",
                control_status,
                agent["id"],
            ),
        )
        requests = [
            dict(row)
            for row in connection.execute(
                "SELECT id,day,minutes,reason,status,kind,app_id,feedback FROM requests WHERE device_id=? ORDER BY created DESC LIMIT 100",
                (agent["id"],),
            )
        ]
        for r in requests:
            r["reason"] = read_text(r["reason"], f"requests:{r['id']}:reason")
            r['feedback'] = read_text(r['feedback'], f"requests:{r['id']}:feedback") if r['feedback'] else ''
        latest = connection.execute('SELECT policy_version FROM devices WHERE id=? AND owner_id=?', (agent['id'],agent['owner_id'])).fetchone()[0]
        issued = connection.execute('SELECT changed_at FROM policy_revisions WHERE device_id=? AND version=?',
                                    (agent['id'],latest)).fetchone()
        # A long-lived online agent still needs a fresh signed 72h policy. Advance
        # the version daily so its next heartbeat fetches and verifies a new lease.
        if not issued or time.time()-issued[0] >= 86400:
            latest = bump(connection,agent['id'],agent['owner_id'])
        used_row = connection.execute('SELECT seconds FROM usage WHERE device_id=? AND day=?', (agent['id'],today())).fetchone()
        return {
            **({'policy': policy_snapshot(connection,agent['id'],agent['owner_id'])} if body.policy_version is None else {}),
            'policy_version': latest,
            'used_seconds': used_row[0] if used_row else 0,
            'clock_alert_receipts': clock_receipts,
            "requests": requests,
            "commands": control.for_device(connection, agent["id"]),
            "server_time": datetime.now(timezone.utc),
            'child_report': reports.summary(connection, agent['owner_id'], agent['child_id'], agent['measurement_mode']),
            'child_audit': child_entries(connection, agent['owner_id'], agent['child_id'], 30),
        }


@app.get('/api/agent/policy', tags=['Agent'])
def get_agent_policy(request: Request, agent=Depends(device)):
    with db(request).connect() as connection:
        return policy_snapshot(connection, agent['id'], agent['owner_id'])


@app.post("/api/agent/requests", tags=["Agent"])
def request_time(body: TimeRequest, request: Request, agent=Depends(device)):
    valid_day(body.day)
    with db(request).connect(write=True) as connection:
        require_ack(connection, agent['id'])
        existing = connection.execute(
            "SELECT * FROM requests WHERE id=? AND device_id=?",
            (str(body.id), agent["id"]),
        ).fetchone()
        if existing:
            if (
                existing["device_id"],
                existing["day"],
                existing["minutes"],
                read_text(existing["reason"], f"requests:{existing['id']}:reason"),
                existing["kind"],
                existing["app_id"],
            ) != (
                agent["id"],
                body.day.isoformat(),
                body.minutes,
                body.reason,
                body.kind,
                body.app_id,
            ):
                raise HTTPException(409, "Mã yêu cầu đã tồn tại với nội dung khác.")
            return {"id": str(body.id), "status": existing["status"]}
        if (
            body.kind == "app"
            and not connection.execute(
                "SELECT 1 FROM applications WHERE device_id=? AND app_id=?",
                (agent["id"], body.app_id),
            ).fetchone()
        ):
            raise HTTPException(
                409, "Ứng dụng chưa có trên thiết bị này; hãy chờ đồng bộ danh sách."
            )
        pending = connection.execute(
            "SELECT COUNT(*) FROM requests WHERE device_id=? AND day=? AND status='pending'",
            (agent["id"], today()),
        ).fetchone()[0]
        if pending >= 5:
            raise HTTPException(429, "Đã có 5 yêu cầu chờ duyệt hôm nay.")
        status = "pending" if body.day.isoformat() == today() else "expired"
        try:
            connection.execute(
                "INSERT INTO requests(id,device_id,day,minutes,reason,status,created,kind,app_id) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    str(body.id),
                    agent["id"],
                    body.day.isoformat(),
                    body.minutes,
                    encrypt(body.reason, f"requests:{body.id}:reason"),
                    status,
                    time.time(),
                    body.kind,
                    body.app_id,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "Mã yêu cầu đã được dùng. Tạo mã mới.") from exc
    return {"id": str(body.id), "status": status}
