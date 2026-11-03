"""M2: parent dashboard, device enrollment, heartbeat, quota and requests."""
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from uuid import UUID, uuid4
import hmac
import secrets
import time

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from mmt_common import ROOT, digest, today
from server import __version__
from server.database import create_database
from server.security import RateLimit, hash_password, same_origin, verify_password

COOKIE = "mmt_parent"
limiter = RateLimit()


@asynccontextmanager
async def lifespan(app):
    app.state.db = create_database()
    yield


app = FastAPI(title="MMT - Đồng Hành", version=__version__, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")


@app.middleware("http")
async def browser_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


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


class Policy(Body):
    daily_minutes: int = Field(ge=1, le=1440, strict=True)


class Usage(Body):
    day: date
    seconds: int = Field(ge=0, le=86400, strict=True)


class Heartbeat(Body):
    usage: list[Usage] = Field(default_factory=list, max_length=31)


class TimeRequest(Body):
    id: UUID
    day: date
    minutes: int = Field(ge=1, le=120, strict=True)
    reason: str = Field(min_length=3, max_length=300)


class Decision(Body):
    approved: bool = Field(strict=True)


def valid_day(day):
    current = date.fromisoformat(today())
    if not current - timedelta(days=30) <= day <= current:
        raise HTTPException(422, "Ngày phải nằm trong 30 ngày gần đây và không ở tương lai.")


def policy_snapshot(connection, device_id):
    row = connection.execute("SELECT id,name,daily_seconds FROM devices WHERE id=?", (device_id,)).fetchone()
    used = connection.execute("SELECT seconds FROM usage WHERE device_id=? AND day=?", (device_id, today())).fetchone()
    bonus = connection.execute("SELECT seconds FROM allowances WHERE device_id=? AND day=?", (device_id, today())).fetchone()
    return {**dict(row), "day": today(), "used_seconds": used[0] if used else 0,
            "bonus_seconds": bonus[0] if bonus else 0}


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
    return {"project": "MMT - Parental Control", "milestone": "M2 - connected demo",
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
    return new_session(request, response)


@app.post("/api/login", tags=["Parent"])
def login(body: Password, request: Request, response: Response):
    same_origin(request)
    limiter.check(("login", request.client.host))
    with db(request).connect() as connection:
        account = connection.execute("SELECT password_hash FROM account").fetchone()
    if not account or not verify_password(body.password, account[0]):
        raise HTTPException(401, "Mật khẩu chưa đúng.")
    return new_session(request, response)


@app.post("/api/logout", tags=["Parent"])
def logout(request: Request, response: Response, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        connection.execute("DELETE FROM sessions WHERE token_hash=?", (session["token_hash"],))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/parent/overview", tags=["Parent"])
def overview(request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        expire_requests(connection)
        devices = []
        for row in connection.execute("SELECT id,last_seen,created FROM devices ORDER BY created"):
            snapshot = policy_snapshot(connection, row["id"])
            snapshot.update(last_seen=row["last_seen"], online=bool(row["last_seen"] and time.time() - row["last_seen"] < 15))
            devices.append(snapshot)
        requests = [dict(row) for row in connection.execute(
            "SELECT r.*,d.name FROM requests r JOIN devices d ON d.id=r.device_id ORDER BY r.created DESC LIMIT 100")]
        start = (date.fromisoformat(today()) - timedelta(days=6)).isoformat()
        totals = {row["day"]: row["seconds"] for row in connection.execute(
            "SELECT day,SUM(seconds) AS seconds FROM usage WHERE day>=? GROUP BY day", (start,))}
    week = [{"day": (date.fromisoformat(start) + timedelta(days=i)).isoformat(),
             "seconds": totals.get((date.fromisoformat(start) + timedelta(days=i)).isoformat(), 0)} for i in range(7)]
    return {"day": today(), "devices": devices, "requests": requests, "week": week}


@app.post("/api/parent/pair-codes", tags=["Parent"])
def create_pair_code(body: PairCode, request: Request, session=Depends(parent)):
    code = secrets.token_hex(4).upper()
    with db(request).connect(write=True) as connection:
        connection.execute("DELETE FROM pair_codes WHERE expires<? AND device_id IS NULL", (time.time(),))
        connection.execute("INSERT INTO pair_codes(code_hash,name,expires) VALUES(?,?,?)",
                           (digest(code), body.name, time.time() + 600))
    return {"code": code, "expires_in": 600, "name": body.name}


@app.put("/api/parent/devices/{device_id}/policy", tags=["Parent"])
def set_policy(device_id: str, body: Policy, request: Request, session=Depends(parent)):
    with db(request).connect(write=True) as connection:
        result = connection.execute("UPDATE devices SET daily_seconds=? WHERE id=?", (body.daily_minutes * 60, device_id))
        if not result.rowcount:
            raise HTTPException(404, "Không tìm thấy thiết bị.")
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
        if body.approved:
            connection.execute("""INSERT INTO allowances VALUES(?,?,?) ON CONFLICT(device_id,day)
                DO UPDATE SET seconds=MIN(86400,allowances.seconds+excluded.seconds)""",
                               (row["device_id"], row["day"], row["minutes"] * 60))
    return {"status": status}


@app.post("/api/agent/enroll", tags=["Agent"])
def enroll(body: Enrollment, request: Request):
    limiter.check(("enroll", request.client.host), maximum=20)
    with db(request).connect(write=True) as connection:
        code = connection.execute("SELECT * FROM pair_codes WHERE code_hash=?", (digest(body.code.upper()),)).fetchone()
        if not code:
            raise HTTPException(400, "Mã ghép đôi không đúng hoặc đã hết hạn.")
        if code["device_id"]:
            known = connection.execute("SELECT token_hash FROM devices WHERE id=?", (code["device_id"],)).fetchone()
            if code["enrollment_id"] == str(body.enrollment_id) and hmac.compare_digest(known[0], digest(body.token)):
                return policy_snapshot(connection, code["device_id"])
            raise HTTPException(409, "Mã này đã được dùng. Hãy tạo mã mới.")
        if code["expires"] < time.time():
            raise HTTPException(400, "Mã ghép đôi đã hết hạn. Hãy tạo mã mới.")
        if connection.execute("SELECT 1 FROM devices WHERE token_hash=?", (digest(body.token),)).fetchone():
            raise HTTPException(409, "Token thiết bị đã được sử dụng.")
        device_id = str(uuid4())
        connection.execute("INSERT INTO devices(id,name,token_hash,created) VALUES(?,?,?,?)",
                           (device_id, code["name"], digest(body.token), time.time()))
        connection.execute("UPDATE pair_codes SET enrollment_id=?,device_id=? WHERE code_hash=?",
                           (str(body.enrollment_id), device_id, digest(body.code.upper())))
        return policy_snapshot(connection, device_id)


@app.post("/api/agent/heartbeat", tags=["Agent"])
def heartbeat(body: Heartbeat, request: Request, agent=Depends(device)):
    if len({row.day for row in body.usage}) != len(body.usage):
        raise HTTPException(422, "Ngày sử dụng bị trùng.")
    for row in body.usage:
        valid_day(row.day)
    with db(request).connect(write=True) as connection:
        expire_requests(connection)
        for row in body.usage:
            connection.execute("""INSERT INTO usage VALUES(?,?,?) ON CONFLICT(device_id,day)
                DO UPDATE SET seconds=MAX(usage.seconds,excluded.seconds)""", (agent["id"], row.day.isoformat(), row.seconds))
        connection.execute("UPDATE devices SET last_seen=? WHERE id=?", (time.time(), agent["id"]))
        requests = [dict(row) for row in connection.execute(
            "SELECT id,day,minutes,reason,status FROM requests WHERE device_id=? ORDER BY created DESC LIMIT 100", (agent["id"],))]
        return {"policy": policy_snapshot(connection, agent["id"]), "requests": requests,
                "server_time": datetime.now(timezone.utc)}


@app.post("/api/agent/requests", tags=["Agent"])
def request_time(body: TimeRequest, request: Request, agent=Depends(device)):
    valid_day(body.day)
    with db(request).connect(write=True) as connection:
        existing = connection.execute("SELECT * FROM requests WHERE id=?", (str(body.id),)).fetchone()
        if existing:
            if (existing["device_id"], existing["day"], existing["minutes"], existing["reason"]) != (
                    agent["id"], body.day.isoformat(), body.minutes, body.reason):
                raise HTTPException(409, "Mã yêu cầu đã tồn tại với nội dung khác.")
            return {"id": str(body.id), "status": existing["status"]}
        pending = connection.execute("SELECT COUNT(*) FROM requests WHERE device_id=? AND day=? AND status='pending'",
                                     (agent["id"], today())).fetchone()[0]
        if pending >= 5:
            raise HTTPException(429, "Đã có 5 yêu cầu chờ duyệt hôm nay.")
        status = "pending" if body.day.isoformat() == today() else "expired"
        connection.execute("INSERT INTO requests(id,device_id,day,minutes,reason,status,created) VALUES(?,?,?,?,?,?,?)",
                           (str(body.id), agent["id"], body.day.isoformat(), body.minutes, body.reason, status, time.time()))
    return {"id": str(body.id), "status": status}
