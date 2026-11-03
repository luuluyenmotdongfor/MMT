"""Device-scoped family presets, temporary exceptions and app access grants."""
import json
import time
from fastapi import HTTPException
from mmt_common import today
from mmt_family import PRESETS, day_end_timestamp
from server.control import audit


def windows_device(connection, device_id):
    row = connection.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy thiết bị.")
    if row["measurement_mode"] != "windows":
        raise HTTPException(409, "Quy tắc này dành cho hồ sơ Windows.")
    return row


def set_family(connection, device_id, body):
    windows_device(connection, device_id)
    connection.execute("UPDATE devices SET family_policy=? WHERE id=?", (body.model_dump_json(), device_id))
    audit(connection, device_id, "family_policy", "Cập nhật hồ sơ và hạn mức nhóm ứng dụng.")
    return body.model_dump()


def apply_preset(connection, device_id, age_band):
    row = windows_device(connection, device_id)
    policy = json.loads(row["family_policy"])
    preset = PRESETS[age_band]
    policy.update(age_band=age_band, group_limits=preset["group_limits"])
    connection.execute("UPDATE devices SET family_policy=?,daily_seconds=? WHERE id=?",
                       (json.dumps(policy), preset["daily_minutes"]*60, device_id))
    audit(connection, device_id, "age_preset", age_band)
    return policy


def exception(connection, device_id, action_id, action):
    row = windows_device(connection, device_id)
    existing = connection.execute("SELECT * FROM exception_actions WHERE id=?", (action_id,)).fetchone()
    if existing:
        if (existing["device_id"], existing["action"]) != (device_id, action):
            raise HTTPException(409, "Mã lệnh đã được dùng với nội dung khác.")
        return json.loads(row["exception_policy"])
    policy = json.loads(row["exception_policy"])
    if action == "break":
        policy["break_until"] = min(day_end_timestamp(), time.time()+900)
    elif action == "suspend":
        policy["suspend_day"] = today()
    else:
        policy = {}
    connection.execute("INSERT INTO exception_actions VALUES(?,?,?,?)", (action_id, device_id, action, time.time()))
    connection.execute("UPDATE devices SET exception_policy=? WHERE id=?", (json.dumps(policy), device_id))
    audit(connection, device_id, "exception_"+action, "Phụ huynh thay đổi ngoại lệ tạm thời.")
    return policy


def grant_app(connection, row):
    until = min(day_end_timestamp(), time.time()+row["minutes"]*60)
    connection.execute("""INSERT INTO app_grants VALUES(?,?,?,?) ON CONFLICT(device_id,app_id,day)
        DO UPDATE SET until=MAX(app_grants.until,excluded.until)""", (row["device_id"], row["app_id"], row["day"], until))
