"""Versioned policy snapshots and field encryption helpers."""

import json
import time
from datetime import date
from fastapi import HTTPException
from shared.common import today
from server import apps
from shared.crypto import decrypt
from shared.policy import sign_policy, OFFLINE_SECONDS


def read_text(value, aad):
    return decrypt(value, aad) if value.startswith("aes1:") else value


def bump(c, device_id, owner_id):
    r = c.execute(
        "UPDATE devices SET policy_version=policy_version+1 WHERE id=? AND owner_id=? RETURNING policy_version",
        (device_id, owner_id),
    ).fetchone()
    if not r:
        raise HTTPException(404, "Không tìm thấy thiết bị.")
    c.execute(
        "INSERT INTO policy_revisions VALUES(?,?,?,?)",
        (f"{device_id}:{r[0]}", device_id, r[0], time.time()),
    )
    return r[0]


def policy_snapshot(connection, device_id, owner_id):
    row = connection.execute(
        """SELECT id,name,daily_seconds,weekday_seconds,weekend_seconds,measurement_mode,activity_state,idle_seconds,
        lock_on_limit,control_ready,control_status,schedule_policy,web_policy,dns_status,family_policy,owner_id,child_id,policy_version,policy_key,revoked_at,needs_reenroll,
        exception_policy,transparency FROM devices WHERE id=? AND owner_id=?""",
        (device_id, owner_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy thiết bị.")
    used = connection.execute(
        "SELECT seconds FROM usage WHERE device_id=? AND day=? AND device_id IN (SELECT id FROM devices WHERE owner_id=?)",
        (device_id, today(), owner_id),
    ).fetchone()
    bonus = connection.execute(
        "SELECT seconds FROM allowances WHERE device_id=? AND day=? AND device_id IN (SELECT id FROM devices WHERE owner_id=?)",
        (device_id, today(), owner_id),
    ).fetchone()
    result = dict(row)
    result['daily_seconds'] = (result['weekend_seconds'] if date.fromisoformat(today()).weekday() >= 5 else result['weekday_seconds']) or result['daily_seconds']
    result["schedule_policy"] = json.loads(result["schedule_policy"])
    result["web_policy"] = json.loads(result["web_policy"])
    result["dns_status"] = json.loads(result["dns_status"])
    result["family_policy"] = json.loads(
        read_text(result["family_policy"], f"devices:{device_id}:family")
    )
    result["name"] = read_text(result["name"], f"devices:{device_id}:name")
    child = connection.execute(
        "SELECT display_name,age_band FROM children WHERE id=? AND owner_id=?",
        (result["child_id"], result["owner_id"]),
    ).fetchone()
    if child:
        result["family_policy"].update(
            child_name=read_text(
                child["display_name"], f"children:{result['child_id']}:name"
            ),
            age_band=child["age_band"],
        )
        if not result['web_policy']:
            from shared.web import default_web_policy
            result['web_policy'] = default_web_policy(child['age_band'])
    policy_key = result.pop("policy_key")
    result["exceptions"] = json.loads(result.pop("exception_policy"))
    result["transparency"] = json.loads(result["transparency"])
    payload = {
        **result,
        "day": today(),
        "used_seconds": used[0] if used else 0,
        "bonus_seconds": bonus[0] if bonus else 0,
        "app_rules": apps.policies(connection, device_id, owner_id),
        "app_today": apps.current_usage(connection, device_id, owner_id),
        "app_grants": [
            dict(g)
            for g in connection.execute(
                "SELECT app_id,day,until FROM app_grants WHERE device_id=? AND day=? AND until>? AND device_id IN (SELECT id FROM devices WHERE owner_id=?)",
                (device_id, today(), time.time(), owner_id),
            )
        ],
    }

    payload.update(
        policy_id=f"{device_id}:{result['policy_version']}",
        expires_at=time.time() + OFFLINE_SECONDS,
    )
    if policy_key:
        return sign_policy(
            payload, decrypt(policy_key, f"devices:{device_id}:policy_key")
        )
    return payload
