"""Parent API, enrollment, heartbeat, quota and separate Windows/demo reports."""
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4
import hmac
import json
import secrets
import os
import time
import asyncio

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from mmt_common import ROOT, digest, today
from server import __version__
from server import control
from server import apps
from mmt_rules import AppRule, Schedule
from mmt_web import WebPolicy
from mmt_family import FamilyPolicy, Preset, RequestDetails
from server import family
from mmt_retention import cleanup, loop as retention_loop
from server.database import create_database
from server.security import RateLimit, hash_password, same_origin, verify_password
from server.push import PushHub, serve as serve_push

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
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]+
                   [h.strip() for h in os.getenv("MMT_ALLOWED_HOSTS", "").split(",") if h.strip() and h.strip() != "*"])
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")


@app.middleware("http")
async def browser_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if request.method in ("POST", "PUT", "DELETE") and request.url.path.startswith("/api/parent/") and response.status_code < 300:
        request.app.state.push.notify()
    return response


@app.websocket("/ws/agent")
async def agent_socket(websocket: WebSocket):
    # Native agents authenticate in a header; never accept tokens in URLs/cookies.
    scheme, _, token = websocket.headers.get("authorization", "").partition(" ")
    with websocket.app.state.db.connect() as connection:
        row = connection.execute("SELECT id FROM devices WHERE token_hash=?", (digest(token),)).fetchone()
    if scheme.lower() != "bearer" or not row or websocket.headers.get("origin"):
        await websocket.close(code=1008)
        return
    await serve_push(websocket, row["id"], websocket.app.state.push)


def db(request: Request):
    return request.app.state.db


def parent(request: Request):
    token = request.cookies.get(COOKIE, "")
    with db(request).connect() as connection:
        session = connection.execute(
            "SELECT * FROM sessions WHERE token_hash=? AND expires>?", (digest(token), time.time())
        ).fetchone()
    if not session:
        raise HTTPException(401, "Hãy đăng nhập phụ huynh.")
    if request.method not in ("GET", "HEAD"):
        same_origin(request)
        if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), session["csrf"]):
            raise HTTPException(403, "Phiên làm việc không hợp lệ. Hãy tải lại trang.")
    return dict(session)


def device(request: Request):
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    with db(request).connect() as connection:
        row = connection.execute("SELECT * FROM devices WHERE token_hash=?", (digest(token),)).fetchone()
    if scheme.lower() != "bearer" or not row:
        raise HTTPException(401, "Thiết bị chưa được ghép đôi hoặc token không hợp lệ.")
    return dict(row)


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Password(Body):
    password: str = Field(min_length=8, max_length=128)


class PairCode(Body):
    name: str = Field(min_length=1, max_length=60)


class Enrollment(Body):
    code: str = Field(pattern=r"^[0-9A-Fa-f]{8}$")
    enrollment_id: UUID
    token: str = Field(min_length=40, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    measurement_mode: Literal["demo", "windows"] = "demo"


class Policy(Body):
    daily_minutes: int = Field(ge=1, le=1440, strict=True)


class Usage(Body):
    day: date
    seconds: int = Field(ge=0, le=86400, strict=True)


class ControlPolicy(Body):
    lock_on_limit: bool = Field(strict=True)


class LockCommand(Body):
    id: UUID


class ExceptionCommand(LockCommand):
    action: Literal["break", "suspend", "resume"]


class Transparency(Body):
    version: Literal["0.6"] = "0.6"
    acknowledged: bool = Field(strict=True)
    at: float = Field(ge=0, le=4102444800)


class CommandResult(Body):
    id: UUID
    status: Literal["warning", "cancelled", "expired", "requested", "locked", "unconfirmed", "failed"]
    detail: str = Field(max_length=180)


class Application(Body):
    app_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    name: str = Field(min_length=1, max_length=260)
    exe_path: str = Field(min_length=1, max_length=2048)
    protected_reason: str = Field(default="", max_length=200)


class AppUsage(Usage):
    app_id: str = Field(pattern=r"^[0-9a-f]{64}$")


class Heartbeat(Body):
    usage: list[Usage] = Field(default_factory=list, max_length=30)
    activity_state: Literal["unknown", "demo_running", "demo_paused", "active", "idle", "locked",
                            "disconnected", "sensor_error", "starting", "unsupported", "resuming", "awaiting_pair", "parent_break"] = "unknown"
    idle_seconds: int | None = Field(default=None, ge=0, le=4294968, strict=True)
    control_ready: bool = False
    control_status: str = Field(default="Agent chưa hỗ trợ điều khiển.", max_length=180)
    command_results: list[CommandResult] = Field(default_factory=list, max_length=20)
    applications: list[Application] = Field(default_factory=list, max_length=100)
    app_usage: list[AppUsage] = Field(default_factory=list, max_length=3000)
    dns_running: bool = Field(default=False, strict=True)
    dns_port: int = Field(default=5353, ge=0, le=65535, strict=True)
    dns_error: str = Field(default="", max_length=180)
    transparency: Transparency | None = None


class TimeRequest(RequestDetails):
    id: UUID
    day: date


class Decision(Body):
    approved: bool = Field(strict=True)


def valid_day(day):
    current = date.fromisoformat(today())
    if not current - timedelta(days=29) <= day <= current:
        raise HTTPException(422, "Ngày phải nằm trong 30 ngày gần đây và không ở tương lai.")


def policy_snapshot(connection, device_id):
    row = connection.execute("""SELECT id,name,daily_seconds,measurement_mode,activity_state,idle_seconds,
        lock_on_limit,control_ready,control_status,schedule_policy,web_policy,dns_status,family_policy,
        exception_policy,transparency FROM devices WHERE id=?""", (device_id,)).fetchone()
    used = connection.execute("SELECT seconds FROM usage WHERE device_id=? AND day=?", (device_id, today())).fetchone()
    bonus = connection.execute("SELECT seconds FROM allowances WHERE device_id=? AND day=?", (device_id, today())).fetchone()
    result = dict(row)
    result["schedule_policy"] = json.loads(result["schedule_policy"])
    result["web_policy"] = json.loads(result["web_policy"])
    result["dns_status"] = json.loads(result["dns_status"])
    result["family_policy"] = json.loads(result["family_policy"])
    result["exceptions"] = json.loads(result.pop("exception_policy"))
    result["transparency"] = json.loads(result["transparency"])
    return {**result, "day": today(), "used_seconds": used[0] if used else 0,
            "bonus_seconds": bonus[0] if bonus else 0, "app_rules": apps.policies(connection, device_id),
            "app_today": apps.current_usage(connection, device_id),
            "app_grants": [dict(g) for g in connection.execute(
                "SELECT app_id,day,until FROM app_grants WHERE device_id=? AND day=? AND until>?",
                (device_id, today(), time.time()))]}


def expire_requests(connection):
    connection.execute("UPDATE requests SET status='expired',decided=? WHERE status='pending' AND day<?",
                       (time.time(), today()))


def new_session(request, response):
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    with db(request).connect(write=True) as connection:
        connection.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
        connection.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), csrf, time.time() + 43200))
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=43200,
                        secure=request.url.scheme == "https", path="/")
    return {"authenticated": True, "setup_required": False, "csrf": csrf}


@app.get("/", tags=["System"])
def index():
    return {"project": "MMT - Parental Control", "milestone": "0.6 - Network and family checkpoint",
            "version": __version__, "health_url": "/health", "docs_url": "/docs", "dashboard_url": "/dashboard"}


@app.get("/health", tags=["System"])
def health():
    return {"status": "ok", "service": "mmt-server", "version": __version__,
            "time_utc": datetime.now(timezone.utc)}


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(ROOT / "web/parent.html")


@app.get("/api/session", tags=["Parent"])
def session(request: Request):
    with db(request).connect() as connection:
        setup_required = not connection.execute("SELECT 1 FROM account").fetchone()
    try:
        return {"setup_required": setup_required, "authenticated": True, "csrf": parent(request)["csrf"]}
    except HTTPException:
        return {"setup_required": setup_required, "authenticated": False}


@app.post("/api/setup", tags=["Parent"])
def setup(body: Password, request: Request, response: Response):
    same_origin(request)
    limiter.check(("setup", request.client.host))
    if request.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403, "Tạo tài khoản lần đầu trên máy chạy server.")
    with db(request).connect(write=True) as connection:
        if connection.execute("SELECT 1 FROM account").fetchone():
            raise HTTPException(409, "Tài khoản đã được tạo. Hãy đăng nhập.")
        connection.execute("INSERT INTO account VALUES(1,?)", (hash_password(body.password),))
        control.audit(connection, None, "account_setup", "Tạo tài khoản phụ huynh.")
    return new_session(request, response)


@app.post("/api/login", tags=["Parent"])
def login(body: Password, request: Request, response: Response):
    same_origin(request)
    limiter.check(("login", request.client.host))
    with db(request).connect() as connection:
        account = connection.execute("SELECT password_hash FROM account").fetchone()
    if not account or not verify_password(body.password, account[0]):
        with db(request).connect(write=True) as connection:
            control.audit(connection, None, "login_failed", "Mật khẩu không hợp lệ.")
        raise HTTPException(401, "Mật khẩu chưa đúng.")
    with db(request).connect(write=True) as connection:
        control.audit(connection, None, "login", "Đăng nhập phụ huynh.")
    return new_session(request, response)


@app.post("/api/logout", tags=["Parent"])
def logout(request: Request, response: Response, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        connection.execute("DELETE FROM sessions WHERE token_hash=?", (session["token_hash"],))
        control.audit(connection, None, "logout", "Đăng xuất phụ huynh.")
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/parent/overview", tags=["Parent"])
def overview(request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        expire_requests(connection)
        control.expire(connection)
        commands = [dict(row) for row in connection.execute(
            "SELECT c.*,d.name FROM commands c JOIN devices d ON d.id=c.device_id ORDER BY c.created DESC LIMIT 50")]
        applications = apps.inventory(connection)
        devices = []
        for row in connection.execute("SELECT id,last_seen,created FROM devices ORDER BY created"):
            snapshot = policy_snapshot(connection, row["id"])
            snapshot.update(last_seen=row["last_seen"], online=bool(row["last_seen"] and time.time() - row["last_seen"] < 15))
            devices.append(snapshot)
        requests = [dict(row) for row in connection.execute(
            "SELECT r.*,d.name FROM requests r JOIN devices d ON d.id=r.device_id ORDER BY r.created DESC LIMIT 100")]
        start = (date.fromisoformat(today()) - timedelta(days=6)).isoformat()
        totals = {(row["day"], row["measurement_mode"]): row["seconds"] for row in connection.execute(
            """SELECT u.day,d.measurement_mode,SUM(u.seconds) AS seconds FROM usage u
               JOIN devices d ON d.id=u.device_id WHERE u.day>=? GROUP BY u.day,d.measurement_mode""", (start,))}
    week = []
    for i in range(7):
        day = (date.fromisoformat(start) + timedelta(days=i)).isoformat()
        real, demo = totals.get((day, "windows"), 0), totals.get((day, "demo"), 0)
        week.append({"day": day, "seconds": real + demo, "windows_seconds": real, "demo_seconds": demo})
    return {"day": today(), "devices": devices, "requests": requests, "week": week,
            "commands": commands, "applications": applications}


@app.get("/api/parent/audit", tags=["Parent"])
def audit_history(request: Request, session=Depends(parent), offset: int = Query(default=0, ge=0, le=100000),
                  limit: int = Query(default=20, ge=1, le=100), device_id: str | None = None):
    where, values = ("WHERE a.device_id=?", (device_id,)) if device_id else ("", ())
    with db(request).connect() as connection:
        total = connection.execute(f"SELECT COUNT(*) FROM audit_events a {where}", values).fetchone()[0]
        items = [dict(r) for r in connection.execute(f"""SELECT a.id,a.device_id,a.action,a.detail,a.at,d.name
            FROM audit_events a LEFT JOIN devices d ON d.id=a.device_id {where}
            ORDER BY a.id DESC LIMIT ? OFFSET ?""", (*values, limit, offset))]
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@app.put("/api/parent/devices/{device_id}/schedule", tags=["Parent"])
def set_schedule(device_id: str, body: Schedule, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        row = connection.execute("SELECT measurement_mode FROM devices WHERE id=?", (device_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy thiết bị.")
        if row[0] != "windows":
            raise HTTPException(409, "Lịch thực thi chỉ áp dụng cho hồ sơ Windows.")
        connection.execute("UPDATE devices SET schedule_policy=? WHERE id=?", (body.model_dump_json(), device_id))
        control.audit(connection, device_id, "schedule_changed", body.model_dump_json())
        return body.model_dump()


@app.put("/api/parent/devices/{device_id}/apps/{app_id}", tags=["Parent"])
def set_app_rule(device_id: str, app_id: str, body: AppRule, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        return apps.set_rule(connection, device_id, app_id, body)


@app.put("/api/parent/devices/{device_id}/web-policy", tags=["Parent"])
def set_web_policy(device_id: str, body: WebPolicy, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        row = connection.execute("SELECT measurement_mode FROM devices WHERE id=?", (device_id,)).fetchone()
        if not row or row[0] != "windows":
            raise HTTPException(409, "Cần thiết bị Windows đã ghép đôi.")
        connection.execute("UPDATE devices SET web_policy=? WHERE id=?", (body.model_dump_json(), device_id))
        control.audit(connection, device_id, "web_policy", "Đã cập nhật quy tắc DNS.")
    return body.model_dump()


@app.put("/api/parent/devices/{device_id}/control-policy", tags=["Parent"])
def set_control_policy(device_id: str, body: ControlPolicy, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        row = connection.execute("SELECT measurement_mode FROM devices WHERE id=?", (device_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy thiết bị.")
        if row[0] != "windows":
            raise HTTPException(409, "Chỉ hồ sơ Windows hỗ trợ khóa màn hình.")
        connection.execute("UPDATE devices SET lock_on_limit=? WHERE id=?", (body.lock_on_limit, device_id))
        control.audit(connection, device_id, "lock_on_limit", str(body.lock_on_limit))
        return policy_snapshot(connection, device_id)


@app.put("/api/parent/devices/{device_id}/family", tags=["Parent"])
def set_family(device_id: str, body: FamilyPolicy, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        return family.set_family(connection, device_id, body)


@app.post("/api/parent/devices/{device_id}/preset", tags=["Parent"])
def apply_preset(device_id: str, body: Preset, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        return family.apply_preset(connection, device_id, body.age_band)


@app.post("/api/parent/devices/{device_id}/exceptions", tags=["Parent"])
def set_exception(device_id: str, body: ExceptionCommand, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        return family.exception(connection, device_id, str(body.id), body.action)


@app.post("/api/parent/devices/{device_id}/commands", tags=["Parent"])
def lock_command(device_id: str, body: LockCommand, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        return control.create(connection, device_id, str(body.id))


@app.post("/api/parent/commands/{command_id}/cancel", tags=["Parent"])
def cancel_command(command_id: str, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        return control.cancel(connection, command_id)


@app.post("/api/parent/pair-codes", tags=["Parent"])
def create_pair_code(body: PairCode, request: Request, session=Depends(parent)):
    code = secrets.token_hex(4).upper()
    with db(request).connect(write=True) as connection:
        connection.execute("DELETE FROM pair_codes WHERE expires<? AND device_id IS NULL", (time.time(),))
        connection.execute("INSERT INTO pair_codes(code_hash,name,expires) VALUES(?,?,?)",
                           (digest(code), body.name, time.time() + 600))
        control.audit(connection, None, "pair_code", "Tạo mã ghép đôi; không ghi mã vào nhật ký.")
    return {"code": code, "expires_in": 600, "name": body.name}


@app.put("/api/parent/devices/{device_id}/policy", tags=["Parent"])
def set_policy(device_id: str, body: Policy, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        result = connection.execute("UPDATE devices SET daily_seconds=? WHERE id=?", (body.daily_minutes * 60, device_id))
        if not result.rowcount:
            raise HTTPException(404, "Không tìm thấy thiết bị.")
        control.audit(connection, device_id, "daily_quota", str(body.daily_minutes))
        return policy_snapshot(connection, device_id)


@app.post("/api/parent/requests/{request_id}/decision", tags=["Parent"])
def decide(request_id: str, body: Decision, request: Request, session=Depends(parent)):
    status = "approved" if body.approved else "rejected"
    with db(request).connect(write=True) as connection:
        row = connection.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy yêu cầu.")
        if row["status"] == status:
            return {"status": status}
        if row["status"] != "pending" or row["day"] != today():
            raise HTTPException(409, "Yêu cầu đã được xử lý hoặc đã hết ngày.")
        connection.execute("UPDATE requests SET status=?,decided=? WHERE id=?", (status, time.time(), request_id))
        if body.approved and row["kind"] == "app":
            family.grant_app(connection, row)
        elif body.approved:
            connection.execute("""INSERT INTO allowances VALUES(?,?,?) ON CONFLICT(device_id,day)
                DO UPDATE SET seconds=MIN(86400,allowances.seconds+excluded.seconds)""",
                               (row["device_id"], row["day"], row["minutes"] * 60))
        control.audit(connection, row["device_id"], "request_"+status, request_id)
    return {"status": status}


@app.post("/api/agent/enroll", tags=["Agent"])
def enroll(body: Enrollment, request: Request):
    limiter.check(("enroll", request.client.host), maximum=20)
    with db(request).connect(write=True) as connection:
        code = connection.execute("SELECT * FROM pair_codes WHERE code_hash=?", (digest(body.code.upper()),)).fetchone()
        if not code:
            raise HTTPException(400, "Mã ghép đôi không đúng hoặc đã hết hạn.")
        if code["device_id"]:
            known = connection.execute("SELECT token_hash,measurement_mode FROM devices WHERE id=?", (code["device_id"],)).fetchone()
            if (code["enrollment_id"] == str(body.enrollment_id) and hmac.compare_digest(known[0], digest(body.token))
                    and known["measurement_mode"] == body.measurement_mode):
                return policy_snapshot(connection, code["device_id"])
            raise HTTPException(409, "Mã này đã được dùng. Hãy tạo mã mới.")
        if code["expires"] < time.time():
            raise HTTPException(400, "Mã ghép đôi đã hết hạn. Hãy tạo mã mới.")
        if connection.execute("SELECT 1 FROM devices WHERE token_hash=?", (digest(body.token),)).fetchone():
            raise HTTPException(409, "Token thiết bị đã được sử dụng.")
        device_id = str(uuid4())
        connection.execute("INSERT INTO devices(id,name,token_hash,created,measurement_mode) VALUES(?,?,?,?,?)",
                           (device_id, code["name"], digest(body.token), time.time(), body.measurement_mode))
        connection.execute("UPDATE pair_codes SET enrollment_id=?,device_id=? WHERE code_hash=?",
                           (str(body.enrollment_id), device_id, digest(body.code.upper())))
        control.audit(connection, device_id, "paired", "Đã ghép đôi thiết bị.")
        return policy_snapshot(connection, device_id)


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
        expire_requests(connection)
        apps.ingest(connection, agent["id"], body.applications, body.app_usage)
        if body.transparency is not None:
            encoded = body.transparency.model_dump_json()
            if json.loads(agent["transparency"]) != body.transparency.model_dump():
                connection.execute("UPDATE devices SET transparency=? WHERE id=?", (encoded, agent["id"]))
                control.audit(connection, agent["id"], "transparency", str(body.transparency.acknowledged))
        connection.execute("UPDATE devices SET dns_status=? WHERE id=?", (json.dumps({
            "running": body.dns_running, "port": body.dns_port, "error": body.dns_error}), agent["id"]))
        control.accept_results(connection, agent["id"], body.command_results)
        control.expire(connection)
        for row in body.usage:
            connection.execute("""INSERT INTO usage VALUES(?,?,?) ON CONFLICT(device_id,day)
                DO UPDATE SET seconds=MAX(usage.seconds,excluded.seconds)""", (agent["id"], row.day.isoformat(), row.seconds))
        connection.execute("""UPDATE devices SET last_seen=?,activity_state=?,idle_seconds=?,control_ready=?,control_status=?
            WHERE id=?""", (time.time(), body.activity_state, body.idle_seconds,
                            body.control_ready and agent["measurement_mode"] == "windows", body.control_status, agent["id"]))
        requests = [dict(row) for row in connection.execute(
            "SELECT id,day,minutes,reason,status,kind,app_id FROM requests WHERE device_id=? ORDER BY created DESC LIMIT 100", (agent["id"],))]
        return {"policy": policy_snapshot(connection, agent["id"]), "requests": requests,
                "commands": control.for_device(connection, agent["id"]),
                "server_time": datetime.now(timezone.utc)}


@app.post("/api/agent/requests", tags=["Agent"])
def request_time(body: TimeRequest, request: Request, agent=Depends(device)):
    valid_day(body.day)
    with db(request).connect(write=True) as connection:
        existing = connection.execute("SELECT * FROM requests WHERE id=?", (str(body.id),)).fetchone()
        if existing:
            if (existing["device_id"], existing["day"], existing["minutes"], existing["reason"], existing["kind"], existing["app_id"]) != (
                    agent["id"], body.day.isoformat(), body.minutes, body.reason, body.kind, body.app_id):
                raise HTTPException(409, "Mã yêu cầu đã tồn tại với nội dung khác.")
            return {"id": str(body.id), "status": existing["status"]}
        if body.kind == "app" and not connection.execute(
                "SELECT 1 FROM applications WHERE device_id=? AND app_id=?", (agent["id"], body.app_id)).fetchone():
            raise HTTPException(409, "Ứng dụng chưa có trên thiết bị này; hãy chờ đồng bộ danh sách.")
        pending = connection.execute("SELECT COUNT(*) FROM requests WHERE device_id=? AND day=? AND status='pending'",
                                     (agent["id"], today())).fetchone()[0]
        if pending >= 5:
            raise HTTPException(429, "Đã có 5 yêu cầu chờ duyệt hôm nay.")
        status = "pending" if body.day.isoformat() == today() else "expired"
        connection.execute("INSERT INTO requests(id,device_id,day,minutes,reason,status,created,kind,app_id) VALUES(?,?,?,?,?,?,?,?,?)",
                           (str(body.id), agent["id"], body.day.isoformat(), body.minutes, body.reason, status, time.time(), body.kind, body.app_id))
    return {"id": str(body.id), "status": status}
