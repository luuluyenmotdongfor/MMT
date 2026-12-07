"""Opaque access tokens and rotating refresh families. Only hashes are retained."""

import secrets
import time
from uuid import uuid4
from shared.common import digest
from server.audit import audit

ACCESS_SECONDS = 900
REFRESH_SECONDS = 30 * 86400


def issue(c, device_id, family_id=None):
    now = time.time()
    family_id = family_id or str(uuid4())
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    for raw, kind, ttl in (
        (access, "access", ACCESS_SECONDS),
        (refresh, "refresh", REFRESH_SECONDS),
    ):
        c.execute(
            "INSERT INTO device_tokens VALUES(?,?,?,?,?,NULL,NULL,?)",
            (digest(raw), device_id, kind, family_id, now + ttl, now),
        )
    return {
        "access_token": access,
        "access_expires_at": now + ACCESS_SECONDS,
        "refresh_token": refresh,
        "refresh_expires_at": now + REFRESH_SECONDS,
        "token_type": "Bearer",
    }


def revoke(c, device_id, reason, family_id=None):
    now = time.time()
    where = " AND family_id=?" if family_id else ""
    params = (now, device_id, family_id) if family_id else (now, device_id)
    c.execute(
        "UPDATE device_tokens SET revoked_at=COALESCE(revoked_at,?) WHERE device_id=?"
        + where,
        params,
    )
    c.execute(
        "INSERT INTO revocations VALUES(?,?,?,?,?)",
        (str(uuid4()), device_id, family_id, now, reason),
    )
    audit(c, device_id, "token_revoked", reason)
