"""Device-scoped family presets, temporary exceptions and app access grants."""

import json
import time
import sqlite3
from fastapi import HTTPException
from shared.common import today
from shared.family import PRESETS, day_end_timestamp
from server.control import audit
from server.policies import bump, read_text
from shared.crypto import encrypt


def windows_device(connection, device_id, owner_id):
    row = connection.execute(
        "SELECT * FROM devices WHERE id=? AND owner_id=?", (device_id, owner_id)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy thiết bị.")
    if row["measurement_mode"] != "windows":
        raise HTTPException(409, "Quy tắc này dành cho hồ sơ Windows.")
    return row


def set_family(connection, device_id, body, owner_id):
    row = windows_device(connection, device_id, owner_id)
    old = json.loads(read_text(row["family_policy"], f"devices:{device_id}:family"))
    if body.age_band == 'custom':
        from shared.web import default_web_policy
        child = connection.execute('SELECT age_band FROM children WHERE id=? AND owner_id=?',
                                   (row['child_id'], owner_id)).fetchone()
        previous_default = default_web_policy(child['age_band'])
        if previous_default:
            connection.execute("UPDATE devices SET web_policy=? WHERE child_id=? AND owner_id=? AND web_policy='{}'",
                               (json.dumps(previous_default), row['child_id'], owner_id))
    connection.execute(
        "UPDATE devices SET family_policy=? WHERE id=? AND owner_id=?",
        (
            encrypt(body.model_dump_json(), f"devices:{device_id}:family"),
            device_id,
            owner_id,
        ),
    )
    connection.execute(
        "UPDATE children SET display_name=?,age_band=? WHERE id=? AND owner_id=?",
        (
            encrypt(body.child_name, f"children:{row['child_id']}:name"),
            body.age_band,
            row["child_id"],
            owner_id,
        ),
    )
    for child_device in connection.execute(
        "SELECT id FROM devices WHERE child_id=? AND owner_id=?",
        (row["child_id"], owner_id),
    ).fetchall():
        bump(connection, child_device["id"], owner_id)
    audit(
        connection,
        device_id,
        "family_policy",
        old_value=old,
        new_value=body.model_dump(),
    )
    return body.model_dump()


def apply_preset(connection, device_id, age_band, owner_id):
    row = windows_device(connection, device_id, owner_id)
    policy = json.loads(read_text(row["family_policy"], f"devices:{device_id}:family"))
    old = dict(policy)
    preset = PRESETS[age_band]
    policy.update(age_band=age_band, group_limits=preset["group_limits"])
    connection.execute(
        "UPDATE devices SET family_policy=?,daily_seconds=?,weekday_seconds=?,weekend_seconds=? WHERE id=? AND owner_id=?",
        (
            encrypt(json.dumps(policy), f"devices:{device_id}:family"),
            preset["daily_minutes"] * 60,
            preset["daily_minutes"] * 60,
            preset["daily_minutes"] * 60,
            device_id,
            owner_id,
        ),
    )
    connection.execute(
        "UPDATE children SET age_band=? WHERE id=? AND owner_id=?",
        (age_band, row["child_id"], owner_id),
    )
    for d in connection.execute(
        "SELECT id FROM devices WHERE child_id=? AND owner_id=?",
        (row["child_id"], owner_id),
    ).fetchall():
        bump(connection, d["id"], owner_id)
    audit(
        connection,
        device_id,
        "age_preset",
        old_value={"policy": old, "daily_seconds": row["daily_seconds"],
                   "weekday_seconds": row["weekday_seconds"], "weekend_seconds": row["weekend_seconds"]},
        new_value={"policy": policy, "daily_seconds": preset["daily_minutes"] * 60,
                   "weekday_seconds": preset["daily_minutes"] * 60, "weekend_seconds": preset["daily_minutes"] * 60},
    )
    return policy


def exception(connection, device_id, action_id, action, owner_id):
    row = windows_device(connection, device_id, owner_id)
    existing = connection.execute(
        "SELECT a.* FROM exception_actions a JOIN devices d ON d.id=a.device_id WHERE a.id=? AND d.owner_id=?",
        (action_id, owner_id),
    ).fetchone()
    if existing:
        if (existing["device_id"], existing["action"]) != (device_id, action):
            raise HTTPException(409, "Mã lệnh đã được dùng với nội dung khác.")
        return json.loads(row["exception_policy"])
    policy = json.loads(row["exception_policy"])
    old = dict(policy)
    if action == "break":
        policy["break_until"] = min(day_end_timestamp(), time.time() + 900)
    elif action == "suspend":
        policy["suspend_day"] = today()
    else:
        policy = {}
    try:
        connection.execute(
            "INSERT INTO exception_actions VALUES(?,?,?,?)",
            (action_id, device_id, action, time.time()),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "Mã lệnh đã được dùng. Tạo mã mới.") from exc
    connection.execute(
        "UPDATE devices SET exception_policy=? WHERE id=? AND owner_id=?",
        (json.dumps(policy), device_id, owner_id),
    )
    bump(connection, device_id, owner_id)
    audit(connection, device_id, "exception_" + action, old_value=old, new_value=policy)
    return policy


def grant_app(connection, row):
    until = min(day_end_timestamp(), time.time() + row["minutes"] * 60)
    connection.execute(
        """INSERT INTO app_grants VALUES(?,?,?,?) ON CONFLICT(device_id,app_id,day)
        DO UPDATE SET until=MAX(app_grants.until,excluded.until)""",
        (row["device_id"], row["app_id"], row["day"], until),
    )
