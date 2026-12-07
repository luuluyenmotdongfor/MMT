"""All resource access must include owner_id in SQL, including mutations."""

import os
import hmac
import time
from fastapi import HTTPException, Request
from shared.common import digest
from server.security import same_origin

COOKIE = "mmt_parent"


def secure_cookie(request):
    dev = os.getenv("OGK_DEV_INSECURE_COOKIE") == "1"
    local = request.url.hostname in (
        "127.0.0.1",
        "localhost",
        "testserver",
    ) and request.client.host in ("127.0.0.1", "::1", "testclient")
    return not (dev and local and request.url.scheme == "http")


def session_user(request: Request):
    with request.app.state.db.connect() as c:
        row = c.execute(
            """SELECT s.token_hash,s.csrf,s.expires,u.* FROM sessions s JOIN users u ON u.id=s.user_id
            WHERE s.token_hash=? AND s.expires>? AND u.enabled=1""",
            (digest(request.cookies.get(COOKIE, "")), time.time()),
        ).fetchone()
    if not row:
        raise HTTPException(401, "Hãy đăng nhập.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        same_origin(request)
        if not hmac.compare_digest(
            request.headers.get("x-csrf-token", ""), row["csrf"]
        ):
            raise HTTPException(403, "CSRF token không hợp lệ.")
    return dict(row)


def parent(request: Request):
    u = session_user(request)
    if u["role"] != "parent":
        raise HTTPException(403, "Chức năng dành cho phụ huynh.")
    return u


def admin(request: Request):
    u = session_user(request)
    if u["role"] != "admin":
        raise HTTPException(403, "Chức năng dành cho quản trị viên.")
    return u


def own_device(c, device_id, owner_id):
    row = c.execute(
        "SELECT * FROM devices WHERE id=? AND owner_id=?", (device_id, owner_id)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy thiết bị.")
    return row


def own_child(c, child_id, owner_id):
    row = c.execute(
        "SELECT * FROM children WHERE id=? AND owner_id=?", (child_id, owner_id)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy hồ sơ trẻ.")
    return row


def access_device(c, token):
    return c.execute(
        """SELECT d.*,t.family_id,t.expires AS token_expires FROM device_tokens t
        JOIN devices d ON d.id=t.device_id JOIN users u ON u.id=d.owner_id WHERE t.token_hash=? AND t.kind='access'
        AND u.enabled=1 AND u.role='parent' AND t.revoked_at IS NULL AND t.expires>? AND d.revoked_at IS NULL AND d.needs_reenroll=0""",
        (digest(token), time.time()),
    ).fetchone()


def device(request: Request):
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    with request.app.state.db.connect() as c:
        row = access_device(c, token)
    if scheme.lower() != "bearer" or not row:
        raise HTTPException(401, "Token thiết bị hết hạn hoặc bị thu hồi.")
    return dict(row)
