"""2.1 auth, explicit consent, enrollment, ownership and activity ingestion.

LO5: NĐ13 is retained as coursework history. Consent receipts identify the
current Law 91/2025 Art24 and Decree 356/2025 Art42; pairing is not identity proof.
"""

from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4
from typing import Literal
import hmac
import json
import secrets
import time
import os
from fastapi import APIRouter, Depends, HTTPException, Request, Response, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from shared.common import digest
from server.access import (
    parent,
    admin,
    session_user,
    device,
    secure_cookie,
    COOKIE,
    own_child,
    own_device,
)
from server.security import hash_password, verify_password, same_origin, RateLimit
from server.audit import audit, child_entries
from server.policies import policy_snapshot, read_text, bump
from server.tokens import issue, revoke
from shared.crypto import b64, encrypt, seal_json, open_json, decrypt
from shared.events import EventBatch
from shared.policy import canonical, erasure_proof
from server import reports
from server.erasure import erase_child, require_ack

router = APIRouter()
limiter = RateLimit()
NOTICE_VERSION = "ogk-2.1"
SCOPE = [
    "app_name",
    "registrable_domain",
    "duration_sec",
    "timestamp",
    "policy_id",
    "device_child_link",
]
LEGAL = {
    "coursework_reference": "13/2023/ND-CP (historical, no longer effective 2026-01-01)",
    "current_law": "91/2025/QH15 Article 24",
    "implementing_decree": "356/2025/ND-CP Article 42",
}


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Setup(Body):
    username: str = Field(default="parent", pattern=r"^[A-Za-z0-9_.-]{3,40}$")
    password: str = Field(min_length=10, max_length=128)


class Login(Body):
    username: str = Field(default="parent", max_length=40)
    password: str = Field(min_length=1, max_length=128)
    new_password: str | None = Field(default=None, min_length=10, max_length=128)


class Child(Body):
    name: str = Field(min_length=1, max_length=60)
    age_band: Literal["6", "7-11", "12-17"]


class UserCreate(Setup):
    role: Literal["parent", "child-view", "admin"] = "parent"
    owner_id: str | None = None
    child_id: str | None = None


class PairCode(Body):
    name: str = Field(min_length=1, max_length=60)
    child_id: str
    target_device_id: str | None = None
    parent_acknowledged: bool = Field(strict=True)
    notice_version: Literal["ogk-2.1"]

    @field_validator("parent_acknowledged")
    @classmethod
    def require_parent(cls, value):
        if not value:
            raise ValueError("Parent agreement is required")
        return value


class Enrollment(Body):
    code: str = Field(pattern=r"^[0-9A-Fa-f]{8}$")
    enrollment_id: UUID
    expected_device_id: str | None = None
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    measurement_mode: Literal["demo", "windows"] = "demo"
    child_acknowledged: bool = Field(strict=True)
    notice_version: Literal["ogk-2.1"]

    @field_validator("child_acknowledged")
    @classmethod
    def require_child(cls, value):
        if not value:
            raise ValueError("Child acknowledgement is required")
        return value


class Refresh(Body):
    device_id: str
    refresh_token: str = Field(min_length=40, max_length=128)


def new_session(request, response, user_id=None):
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    lifetime = 43200 if user_id else 600
    with request.app.state.db.connect(write=True) as c:
        c.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
        c.execute(
            "DELETE FROM sessions WHERE token_hash=?",
            (digest(request.cookies.get(COOKIE, "")),),
        )
        c.execute(
            "INSERT INTO sessions(token_hash,csrf,expires,user_id) VALUES(?,?,?,?)",
            (digest(token), csrf, time.time() + lifetime, user_id),
        )
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=secure_cookie(request),
        samesite="lax",
        max_age=lifetime,
        path="/",
    )
    return {"authenticated": bool(user_id), "csrf": csrf}


def browser_write(request):
    same_origin(request)
    with request.app.state.db.connect() as c:
        row = c.execute(
            "SELECT csrf FROM sessions WHERE token_hash=? AND expires>?",
            (digest(request.cookies.get(COOKIE, "")), time.time()),
        ).fetchone()
    if not row or not hmac.compare_digest(
        request.headers.get("x-csrf-token", ""), row[0]
    ):
        raise HTTPException(
            403, "Tải lại trang để nhận CSRF token trước khi đăng nhập."
        )


def create_user(c, body):
    if c.execute("SELECT 1 FROM users WHERE username=?", (body.username,)).fetchone():
        raise HTTPException(409, "Tên đăng nhập đã được dùng.")
    uid = str(uuid4())
    owner = (
        uid
        if body.role == "parent"
        else body.owner_id
        if body.role == "child-view"
        else None
    )
    if body.role == "child-view":
        if not body.owner_id or not body.child_id:
            raise HTTPException(422, "Cần liên kết phụ huynh và trẻ.")
        own_child(c, body.child_id, body.owner_id)
    elif body.owner_id or body.child_id:
        raise HTTPException(422, "Role này không nhận child_id/owner_id bên ngoài.")
    c.execute(
        "INSERT INTO users(id,username,role,password_hash,owner_id,child_id,created) VALUES(?,?,?,?,?,?,?)",
        (
            uid,
            body.username,
            body.role,
            hash_password(body.password),
            owner,
            body.child_id,
            time.time(),
        ),
    )
    return uid


@router.get("/api/session")
def session(request: Request, response: Response):
    with request.app.state.db.connect() as c:
        needed = not c.execute("SELECT 1 FROM users WHERE enabled=1").fetchone()
    try:
        u = session_user(request)
        return {
            "authenticated": True,
            "setup_required": needed,
            "csrf": u["csrf"],
            "role": u["role"],
            "username": u["username"],
        }
    except HTTPException:
        return {**new_session(request, response), "setup_required": needed}


@router.post("/api/setup")
def setup(body: Setup, request: Request, response: Response):
    browser_write(request)
    limiter.check(("setup", request.client.host))
    if request.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403, "Tạo tài khoản đầu tiên tại máy server.")
    with request.app.state.db.connect(write=True) as c:
        if c.execute("SELECT 1 FROM users WHERE enabled=1").fetchone():
            raise HTTPException(409, "Đã có tài khoản. Hãy đăng nhập.")
        uid = create_user(c, UserCreate(**body.model_dump()))
        audit(
            c,
            None,
            "account_setup",
            actor=uid,
            role="parent",
            owner_id=uid,
            new_value={"username": body.username},
        )
    return {
        **new_session(request, response, uid),
        "setup_required": False,
        "role": "parent",
    }


@router.post("/api/login")
def login(body: Login, request: Request, response: Response):
    browser_write(request)
    limiter.check(("login", request.client.host))
    failure = None
    uid = None
    with request.app.state.db.connect(write=True) as c:
        u = c.execute(
            "SELECT * FROM users WHERE username=? AND enabled=1", (body.username,)
        ).fetchone()
        if u and u["locked_until"] > time.time():
            failure = (423, "Tài khoản tạm khóa 15 phút sau 5 lần sai.")
        elif not u or not verify_password(body.password, u["password_hash"]):
            if u:
                count = (u["failed_attempts"] if u["locked_until"] == 0 else 0) + 1
                c.execute(
                    "UPDATE users SET failed_attempts=?,locked_until=? WHERE id=?",
                    (count, time.time() + 900 if count >= 5 else 0, u["id"]),
                )
                audit(
                    c,
                    None,
                    "login_failed",
                    actor=u["id"],
                    role=u["role"],
                    owner_id=u["owner_id"],
                    new_value={"failed_attempts": count},
                )
            failure = (401, "Thông tin đăng nhập không đúng.")
        elif len(body.password) < 10 and not body.new_password:
            failure = (428, "Mật khẩu cũ dưới 10 ký tự. Nhập mật khẩu mới để nâng cấp.")
        else:
            uid = u["id"]
            if not u["password_hash"].startswith("scrypt$") or body.new_password:
                c.execute(
                    "UPDATE users SET password_hash=? WHERE id=?",
                    (hash_password(body.new_password or body.password), uid),
                )
                if body.new_password:
                    c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            c.execute(
                "UPDATE users SET failed_attempts=0,locked_until=0 WHERE id=?", (uid,)
            )
            audit(c, None, "login", actor=uid, role=u["role"], owner_id=u["owner_id"])
    # Raise only after the failed-attempt/audit transaction has committed.
    if failure:
        raise HTTPException(*failure)
    return {
        **new_session(request, response, uid),
        "setup_required": False,
        "role": u["role"],
    }


@router.post("/api/logout")
def logout(request: Request, response: Response, u=Depends(session_user)):
    with request.app.state.db.connect(write=True) as c:
        c.execute(
            "DELETE FROM sessions WHERE token_hash=? AND user_id=?",
            (u["token_hash"], u["id"]),
        )
        audit(c, None, "logout", actor=u["id"], role=u["role"], owner_id=u["owner_id"])
    response.delete_cookie(
        COOKIE, path="/", secure=secure_cookie(request), httponly=True, samesite="lax"
    )
    return {"ok": True}


@router.post("/api/admin/users")
def add_user(body: UserCreate, request: Request, u=Depends(admin)):
    with request.app.state.db.connect(write=True) as c:
        uid = create_user(c, body)
        audit(c, None, "user_created", new_value={"user_id": uid, "role": body.role})
    return {"id": uid, "role": body.role}


@router.get("/api/parent/children")
def children(request: Request, u=Depends(parent)):
    with request.app.state.db.connect() as c:
        rows = c.execute(
            "SELECT * FROM children WHERE owner_id=? AND id NOT IN (SELECT child_id FROM erased_children) ORDER BY created",
            (u["id"],),
        ).fetchall()
    items = []
    for r in rows:
        name = read_text(r["display_name"], f"children:{r['id']}:name")
        if r["age_band"] == "custom" and name == "Hồ sơ đã xóa":
            continue
        items.append({"id": r["id"], "name": name, "age_band": r["age_band"]})
    return {"items": items}


@router.post("/api/parent/children")
def add_child(body: Child, request: Request, u=Depends(parent)):
    cid = str(uuid4())
    with request.app.state.db.connect(write=True) as c:
        c.execute(
            "INSERT INTO children VALUES(?,?,?,?,?)",
            (
                cid,
                u["id"],
                encrypt(body.name, f"children:{cid}:name"),
                body.age_band,
                time.time(),
            ),
        )
        audit(
            c,
            None,
            "child_created",
            owner_id=u["id"],
            child_id=cid,
            new_value=body.model_dump(),
        )
    return {"id": cid}


@router.post("/api/parent/children/{child_id}/viewer")
def viewer(child_id: str, body: Setup, request: Request, u=Depends(parent)):
    with request.app.state.db.connect(write=True) as c:
        own_child(c, child_id, u["id"])
        uid = create_user(
            c,
            UserCreate(
                **body.model_dump(),
                role="child-view",
                owner_id=u["id"],
                child_id=child_id,
            ),
        )
        audit(
            c, None, "child_view_created", child_id=child_id, new_value={"user_id": uid}
        )
    return {"id": uid, "role": "child-view"}


@router.get("/api/consent-notice")
def consent_notice():
    return {
        "version": NOTICE_VERSION,
        "scope": SCOPE,
        "legal_basis": LEGAL,
        "text": "Chỉ ghi tên ứng dụng, tên miền và thời gian. Không chụp màn hình, ghi phím hoặc đọc tin nhắn. Con và phụ huynh cùng xem dữ liệu. Có thể rút đồng ý.",
    }


@router.post("/api/parent/pair-codes")
def pair_code(body: PairCode, request: Request, u=Depends(parent)):
    code = secrets.token_hex(4).upper()
    now = time.time()
    with request.app.state.db.connect(write=True) as c:
        own_child(c, body.child_id, u["id"])
        if body.target_device_id:
            dev = own_device(c, body.target_device_id, u["id"])
            if dev["child_id"] != body.child_id:
                raise HTTPException(409, "Ghép lại phải giữ đúng hồ sơ trẻ.")
        c.execute("DELETE FROM pair_codes WHERE expires<?", (now,))
        c.execute(
            """INSERT INTO pair_codes(code_hash,name,expires,owner_id,child_id,target_device_id,parent_consent_at,notice_version)
          VALUES(?,?,?,?,?,?,?,?)""",
            (
                digest(code),
                encrypt(body.name, "pair:" + digest(code) + ":name"),
                now + 600,
                u["id"],
                body.child_id,
                body.target_device_id,
                now,
                NOTICE_VERSION,
            ),
        )
        audit(
            c,
            None,
            "pair_code",
            child_id=body.child_id,
            new_value={
                "child_id": body.child_id,
                "scope": SCOPE,
                "notice_version": NOTICE_VERSION,
                "target_device_id": body.target_device_id,
            },
        )
    return {"code": code, "expires_in": 600, "name": body.name}


@router.post("/api/agent/enroll")
def enroll(body: Enrollment, request: Request):
    limiter.check(("enroll", request.client.host), 20)
    code_hash = digest(body.code.upper())
    payload_hash = digest(canonical(body.model_dump(mode="json")).decode())
    with request.app.state.db.connect(write=True) as c:
        code = c.execute(
            "SELECT * FROM pair_codes WHERE code_hash=? AND expires>?",
            (code_hash, time.time()),
        ).fetchone()
        if not code:
            raise HTTPException(400, "Mã không đúng hoặc đã hết hạn.")
        if code["device_id"]:
            if code["payload_hash"] != payload_hash:
                raise HTTPException(409, "Mã đã được dùng với nội dung khác.")
            result = open_json(
                code["response_cipher"], "pair:" + code_hash + ":response"
            )
            active = c.execute(
                "SELECT 1 FROM device_tokens WHERE token_hash=? AND revoked_at IS NULL AND expires>?",
                (digest(result["refresh_token"]), time.time()),
            ).fetchone()
            if not active:
                raise HTTPException(409, "Lần ghép này đã được thay thế. Tạo mã mới.")
            return result
        if (
            body.expected_device_id
            and body.expected_device_id != code["target_device_id"]
        ):
            raise HTTPException(
                409, "Phụ huynh cần chọn đúng thiết bị cũ khi tạo mã ghép lại."
            )
        cid, owner = code["child_id"], code["owner_id"]
        own_child(c, cid, owner)
        did = code["target_device_id"] or str(uuid4())
        name = read_text(code["name"], "pair:" + code_hash + ":name")
        key = b64(os.urandom(32))
        if code["target_device_id"]:
            old = own_device(c, did, owner)
            require_ack(c, did)
            if old["measurement_mode"] != body.measurement_mode:
                raise HTTPException(409, "Không đổi loại đo khi ghép lại.")
            revoke(c, did, "parent_reenrollment")
            c.execute(
                "UPDATE consent_receipts SET withdrawn_at=? WHERE device_id=? AND owner_id=? AND withdrawn_at IS NULL",
                (time.time(), did, owner),
            )
            c.execute(
                "UPDATE devices SET revoked_at=NULL,needs_reenroll=0,fingerprint_hash=?,policy_key=? WHERE id=? AND owner_id=?",
                (
                    digest(body.fingerprint),
                    encrypt(key, f"devices:{did}:policy_key"),
                    did,
                    owner,
                ),
            )
            bump(c, did, owner)
        else:
            c.execute(
                """INSERT INTO devices(id,name,token_hash,created,measurement_mode,owner_id,child_id,policy_key,fingerprint_hash,needs_reenroll,family_policy)
              VALUES(?,?,?,?,?,?,?,?,?,0,?)""",
                (
                    did,
                    encrypt(name, f"devices:{did}:name"),
                    digest(secrets.token_urlsafe(32)),
                    time.time(),
                    body.measurement_mode,
                    owner,
                    cid,
                    encrypt(key, f"devices:{did}:policy_key"),
                    digest(body.fingerprint),
                    encrypt("{}", f"devices:{did}:family"),
                ),
            )
            c.execute(
                "INSERT INTO policy_revisions VALUES(?,?,1,?)",
                (did + ":1", did, time.time()),
            )
        receipt = str(uuid4())
        c.execute(
            "INSERT INTO consent_receipts VALUES(?,?,?,?,?,?,?,?,?,?,NULL)",
            (
                receipt,
                owner,
                cid,
                did,
                seal_json(SCOPE, f"consent:{receipt}:scope"),
                code["parent_consent_at"],
                time.time(),
                json.dumps(LEGAL),
                digest(body.fingerprint),
                NOTICE_VERSION,
            ),
        )
        credentials = issue(c, did)
        result = {
            **policy_snapshot(c, did, owner),
            **credentials,
            "policy_key": key,
            "consent_receipt_id": receipt,
        }
        c.execute(
            "UPDATE pair_codes SET enrollment_id=?,device_id=?,payload_hash=?,response_cipher=? WHERE code_hash=?",
            (
                str(body.enrollment_id),
                did,
                payload_hash,
                seal_json(result, "pair:" + code_hash + ":response"),
                code_hash,
            ),
        )
        audit(
            c,
            did,
            "paired",
            actor=did,
            role="device",
            new_value={
                "consent_receipt_id": receipt,
                "scope": SCOPE,
                "legal_basis": LEGAL,
            },
        )
        return result


@router.post("/api/agent/refresh")
def refresh(body: Refresh, request: Request):
    limiter.check(("refresh", request.client.host), 30)
    failure = False
    with request.app.state.db.connect(write=True) as c:
        row = c.execute(
            """SELECT t.*,d.revoked_at AS device_revoked FROM device_tokens t JOIN devices d ON d.id=t.device_id JOIN users u ON u.id=d.owner_id
          WHERE u.enabled=1 AND d.needs_reenroll=0 AND t.token_hash=? AND t.device_id=? AND t.kind='refresh' """,
            (digest(body.refresh_token), body.device_id),
        ).fetchone()
        if not row:
            failure = True
        elif row["revoked_at"] is not None:
            revoke(c, body.device_id, "refresh_reuse", row["family_id"])
            failure = True
        elif row["expires"] <= time.time() or row["device_revoked"] is not None:
            failure = True
        else:
            result = issue(c, body.device_id, row["family_id"])
            c.execute(
                "UPDATE device_tokens SET revoked_at=?,rotated_to=? WHERE token_hash=?",
                (time.time(), digest(result["refresh_token"]), row["token_hash"]),
            )
            # Existing access tokens expire naturally in at most 15 min; revocation kills the whole family.
            audit(
                c,
                body.device_id,
                "token_refreshed",
                actor=body.device_id,
                role="device",
                new_value={"family_id": row["family_id"]},
            )
    if failure:
        raise HTTPException(
            401,
            "Refresh token hết hạn, đã dùng hoặc bị thu hồi. Ghép lại với phụ huynh.",
        )
    return result


@router.delete("/api/parent/devices/{device_id}")
def remove_device(device_id: str, request: Request, u=Depends(parent)):
    with request.app.state.db.connect(write=True) as c:
        old = own_device(c, device_id, u["id"])
        revoke(c, device_id, "parent_removed_device")
        c.execute(
            "UPDATE devices SET revoked_at=?,needs_reenroll=1 WHERE id=? AND owner_id=?",
            (time.time(), device_id, u["id"]),
        )
        c.execute(
            "UPDATE consent_receipts SET withdrawn_at=? WHERE device_id=? AND owner_id=? AND withdrawn_at IS NULL",
            (time.time(), device_id, u["id"]),
        )
        audit(
            c,
            device_id,
            "device_removed",
            old_value={"revoked": old["revoked_at"] is not None},
            new_value={"revoked": True},
        )
    return {"ok": True}


@router.post("/api/agent/events/batch")
def events(body: EventBatch, request: Request, d=Depends(device)):
    accepted = []
    duplicates = []
    now = datetime.now(timezone.utc)
    with request.app.state.db.connect(write=True) as c:
        require_ack(c, d['id'])
        for item in body.items:
            e = item.event
            key = str(item.idempotency_key)
            if (e.device_id, e.child_id) != (d["id"], d["child_id"]):
                raise HTTPException(403, "Event không thuộc thiết bị/trẻ này.")
            if not now - timedelta(days=90) <= e.ts <= now + timedelta(minutes=5):
                raise HTTPException(422, "Event nằm ngoài khoảng thời gian nhận.")
            if not c.execute(
                "SELECT 1 FROM policy_revisions WHERE policy_id=? AND device_id=?",
                (e.policy_id, d["id"]),
            ).fetchone():
                raise HTTPException(422, "Policy event không thuộc thiết bị.")
            data = e.model_dump(mode="json")
            old = c.execute(
                "SELECT * FROM events WHERE device_id=? AND idempotency_key=?",
                (d["id"], key),
            ).fetchone()
            if old:
                old = dict(old)
                old.pop("idempotency_key")
                old["subject"] = (
                    decrypt(old["subject"], f"event:{d['id']}:{key}")
                    if old["subject"]
                    else None
                )
                if old != data:
                    raise HTTPException(409, "Idempotency key đã dùng cho event khác.")
                duplicates.append(key)
                continue
            subject = (
                encrypt(e.subject, f"event:{d['id']}:{key}") if e.subject else None
            )
            c.execute(
                "INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
                (
                    data["ts"],
                    d["id"],
                    d["child_id"],
                    e.type,
                    subject,
                    e.duration_sec,
                    e.policy_id,
                    key,
                ),
            )
            accepted.append(key)
    return {"accepted": accepted, "duplicates": duplicates}


@router.delete('/api/parent/children/{child_id}/data')
def delete_child_data(child_id: str, request: Request, u=Depends(parent)):
    with request.app.state.db.connect(write=True) as c:
        result = erase_child(c, child_id, u['id'])
    with request.app.state.db.connect() as c:
        c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    request.app.state.push.notify()
    return result


@router.get('/api/agent/erasure')
def erasure_status(request: Request, d=Depends(device)):
    with request.app.state.db.connect() as c:
        row = c.execute('SELECT generation,ack_at FROM erase_jobs WHERE device_id=?', (d['id'],)).fetchone()
    return {'generation':row['generation'] if row and row['ack_at'] is None else 0}


class ErasureAck(Body):
    generation: int = Field(ge=1, strict=True)


@router.post('/api/agent/erasure/ack')
def erasure_ack(body: ErasureAck, request: Request, d=Depends(device)):
    with request.app.state.db.connect(write=True) as c:
        return confirm_erasure(c, d, body.generation)


def confirm_erasure(c, d, generation):
    row = c.execute('SELECT generation,ack_at FROM erase_jobs WHERE device_id=?', (d['id'],)).fetchone()
    if not row or row['generation'] != generation:
        raise HTTPException(409,'Phiên xóa không hợp lệ.')
    if row['ack_at'] is not None:
        return {'ok': True}
    c.execute('UPDATE erase_jobs SET ack_at=? WHERE device_id=? AND generation=?',
              (time.time(),d['id'],generation))
    revoke(c,d['id'],'child_data_erased')
    c.execute('UPDATE devices SET revoked_at=?,needs_reenroll=1 WHERE id=? AND owner_id=?',
              (time.time(),d['id'],d['owner_id']))
    return {'ok':True}


class ErasureReceipt(Body):
    device_id: str = Field(min_length=1, max_length=64)
    generation: int = Field(default=0, ge=0, strict=True)
    proof: str = Field(pattern=r'^[0-9a-f]{64}$')


@router.post('/api/agent/erasure/receipt')
def offline_erasure(body: ErasureReceipt, request: Request):
    # A pairing-specific proof grants only polling for a wipe or acknowledging
    # that generation. A removed device never regains access to policy or data.
    with request.app.state.db.connect(write=bool(body.generation)) as c:
        row = c.execute('SELECT id,owner_id,policy_key FROM devices WHERE id=?',
                        (body.device_id,)).fetchone()
        key = decrypt(row['policy_key'], f'devices:{body.device_id}:policy_key') if row and row['policy_key'] else None
        if not key or not hmac.compare_digest(body.proof, erasure_proof(key, body.device_id, body.generation)):
            raise HTTPException(401, 'Không xác thực được biên nhận xóa.')
        if body.generation:
            return confirm_erasure(c, row, body.generation)
        job = c.execute('SELECT generation,ack_at FROM erase_jobs WHERE device_id=?', (row['id'],)).fetchone()
        return {'generation': job['generation'] if job else 0, 'acknowledged': bool(job and job['ack_at'])}


class UninstallAuthorization(Body):
    password: str = Field(min_length=1,max_length=128)


@router.post('/api/agent/uninstall/authorize')
def authorize_uninstall(body: UninstallAuthorization, request: Request, d=Depends(device)):
    limiter.check(('uninstall', request.client.host))
    denied=False
    with request.app.state.db.connect(write=True) as c:
        owner=c.execute("SELECT id,password_hash,failed_attempts,locked_until FROM users WHERE id=? AND role='parent' AND enabled=1",
                        (d['owner_id'],)).fetchone()
        if not owner or owner['locked_until'] > time.time():
            raise HTTPException(423,'Tài khoản phụ huynh đang khóa; thử lại sau.')
        if not verify_password(body.password,owner['password_hash']):
            failures = (owner['failed_attempts'] if not owner['locked_until'] else 0) + 1
            c.execute('UPDATE users SET failed_attempts=?,locked_until=? WHERE id=?',
                      (failures,time.time()+900 if failures>=5 else 0,owner['id']))
            denied=True
        else:
            c.execute('UPDATE users SET failed_attempts=0,locked_until=0 WHERE id=?',(owner['id'],))
            audit(c,d['id'],'authorized_uninstall',new_value={'token_revoked':True})
            revoke(c,d['id'],'authorized_uninstall')
            c.execute('UPDATE devices SET revoked_at=?,needs_reenroll=1 WHERE id=? AND owner_id=?',
                      (time.time(),d['id'],d['owner_id']))
    if denied:
        raise HTTPException(401,'Mật khẩu phụ huynh không đúng.')
    return {'ok':True}


@router.get("/api/reports/events")
def report_events(
    request: Request,
    child_id: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    u=Depends(session_user),
):
    if u["role"] == "admin":
        raise HTTPException(403, "Admin vận hành không tự có quyền xem dữ liệu trẻ.")
    cid = u["child_id"] if u["role"] == "child-view" else child_id
    if u["role"] == "child-view" and child_id and child_id != cid:
        raise HTTPException(404, "Không tìm thấy hồ sơ trẻ.")
    with request.app.state.db.connect() as c:
        if cid:
            own_child(c, cid, u["owner_id"])
        rows = c.execute(
            """SELECT e.* FROM events e JOIN children c ON c.id=e.child_id
          WHERE c.owner_id=? AND (? IS NULL OR e.child_id=?) ORDER BY e.ts DESC,e.idempotency_key LIMIT ? OFFSET ?""",
            (u["owner_id"], cid, cid, limit, offset),
        ).fetchall()
    items = []
    for row in rows:
        r = dict(row)
        key = r.pop("idempotency_key")
        r["subject"] = (
            decrypt(r["subject"], f"event:{r['device_id']}:{key}")
            if r["subject"]
            else None
        )
        items.append(r)
    return {"items": items, "offset": offset, "limit": limit}


def report_scope(c, u, child_id):
    if u['role'] == 'admin':
        raise HTTPException(403, 'Quản trị viên không xem dữ liệu trẻ.')
    cid = u['child_id'] if u['role'] == 'child-view' else child_id
    if u['role'] == 'child-view' and child_id and child_id != cid:
        raise HTTPException(404, 'Không tìm thấy hồ sơ trẻ.')
    if cid:
        own_child(c, cid, u['owner_id'])
    return cid


@router.get('/api/reports/summary')
def report_summary(request: Request, child_id: str | None = None,
                   measurement_mode: Literal['demo','windows'] | None = None, u=Depends(session_user)):
    with request.app.state.db.connect() as c:
        cid = report_scope(c, u, child_id)
        return reports.summary(c, u['owner_id'], cid, measurement_mode)


@router.get('/api/reports/export')
def report_export(request: Request, format: Literal['csv','pdf'], child_id: str | None = None,
                  measurement_mode: Literal['demo','windows'] | None = None, u=Depends(session_user)):
    with request.app.state.db.connect() as c:
        cid = report_scope(c, u, child_id)
        data = reports.summary(c, u['owner_id'], cid, measurement_mode)
    content = reports.csv_bytes(data) if format == 'csv' else reports.pdf_bytes(data)
    return Response(content, media_type='text/csv; charset=utf-8' if format == 'csv' else 'application/pdf',
                    headers={'Content-Disposition':f'attachment; filename="ogk-week.{format}"'})


@router.get("/api/child/audit")
def child_audit(
    request: Request,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    u=Depends(session_user),
):
    if u["role"] != "child-view":
        raise HTTPException(403, "Cần vai trò child-view.")
    with request.app.state.db.connect() as c:
        result = child_entries(c, u['owner_id'], u['child_id'], limit, offset)
    return {"items": result, "offset": offset, "limit": limit}
