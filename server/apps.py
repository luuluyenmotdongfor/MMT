"""Device-scoped app inventory, policies, and cumulative foreground usage."""

from datetime import date, timedelta
import json
import time

from fastapi import HTTPException
from shared.common import today
from server.control import audit


def ingest(connection, device_id, applications, usage):
    if len({row.app_id for row in applications}) != len(applications):
        raise HTTPException(422, "Danh sách ứng dụng bị trùng.")
    if len({(row.app_id, row.day) for row in usage}) != len(usage):
        raise HTTPException(422, "Thời gian ứng dụng bị trùng.")
    for app in applications:
        if not connection.execute(
            "SELECT 1 FROM applications WHERE device_id=? AND app_id=?",
            (device_id, app.app_id),
        ).fetchone():
            count = connection.execute(
                "SELECT COUNT(*) FROM applications WHERE device_id=?", (device_id,)
            ).fetchone()[0]
            if count >= 100:
                raise HTTPException(
                    409, "Bản lab hỗ trợ tối đa 100 mã ứng dụng mỗi thiết bị."
                )
        connection.execute(
            """INSERT INTO applications VALUES(?,?,?,?,?,?)
            ON CONFLICT(device_id,app_id) DO UPDATE SET name=excluded.name,exe_path=excluded.exe_path,
            protected_reason=excluded.protected_reason,last_seen=excluded.last_seen""",
            (device_id, app.app_id, app.name, "", app.protected_reason, time.time()),
        )
    for row in usage:
        if not connection.execute(
            "SELECT 1 FROM applications WHERE device_id=? AND app_id=?",
            (device_id, row.app_id),
        ).fetchone():
            raise HTTPException(409, "Ứng dụng chưa đăng ký với thiết bị này.")
        connection.execute(
            """INSERT INTO application_usage VALUES(?,?,?,?)
            ON CONFLICT(device_id,app_id,day) DO UPDATE SET seconds=MAX(application_usage.seconds,excluded.seconds)""",
            (device_id, row.app_id, row.day.isoformat(), row.seconds),
        )


def policies(connection, device_id, owner_id):
    return [
        {"app_id": row["app_id"], **json.loads(row["policy"])}
        for row in connection.execute(
            "SELECT app_id,policy FROM application_rules WHERE device_id=? AND device_id IN (SELECT id FROM devices WHERE owner_id=?)",
            (device_id, owner_id),
        )
    ]


def current_usage(connection, device_id, owner_id):
    return [
        dict(row)
        for row in connection.execute(
            "SELECT app_id,seconds FROM application_usage WHERE device_id=? AND day=? AND device_id IN (SELECT id FROM devices WHERE owner_id=?)",
            (device_id, today(), owner_id),
        )
    ]


def inventory(connection, owner_id):
    start = (date.fromisoformat(today()) - timedelta(days=6)).isoformat()
    result = []
    for row in connection.execute(
        """SELECT a.*,d.name AS device_name,r.policy,
            COALESCE(u.seconds,0) AS used_seconds,
            COALESCE((SELECT SUM(w.seconds) FROM application_usage w
                WHERE w.device_id=a.device_id AND w.app_id=a.app_id AND w.day>=?),0) AS week_seconds
            FROM applications a JOIN devices d ON d.id=a.device_id
            LEFT JOIN application_rules r ON r.device_id=a.device_id AND r.app_id=a.app_id
            LEFT JOIN application_usage u ON u.device_id=a.device_id AND u.app_id=a.app_id AND u.day=?
            WHERE d.owner_id=?
              AND d.revoked_at IS NULL
              AND d.id NOT IN (SELECT device_id FROM erase_jobs)
              AND d.child_id NOT IN (SELECT child_id FROM erased_children)
            ORDER BY a.last_seen DESC""",
        (start, today(), owner_id),
    ):
        record = dict(row)
        record.pop("exe_path", None)
        from server.policies import read_text

        record["device_name"] = read_text(
            record["device_name"], f"devices:{record['device_id']}:name"
        )
        record["rule"] = json.loads(record.pop("policy") or "null")
        result.append(record)
    return result


def set_rule(connection, device_id, app_id, rule, owner_id):
    row = connection.execute(
        "SELECT a.* FROM applications a JOIN devices d ON d.id=a.device_id WHERE a.device_id=? AND a.app_id=? AND d.owner_id=?",
        (device_id, app_id, owner_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Chưa thấy ứng dụng này trên thiết bị.")
    if row["protected_reason"] and rule.enabled:
        raise HTTPException(409, "Ứng dụng được bảo vệ: " + row["protected_reason"])
    old = connection.execute(
        "SELECT policy FROM application_rules WHERE device_id=? AND app_id=? AND device_id IN (SELECT id FROM devices WHERE owner_id=?)",
        (device_id, app_id, owner_id),
    ).fetchone()
    data = rule.model_dump()
    data['process_name'] = data['process_name'] or row['name'].lower()
    data['actor'] = 'Phụ huynh'
    connection.execute(
        """INSERT INTO application_rules VALUES(?,?,?) ON CONFLICT(device_id,app_id)
        DO UPDATE SET policy=excluded.policy""",
        (device_id, app_id, json.dumps(data)),
    )
    audit(
        connection,
        device_id,
        "app_rule",
        old_value=json.loads(old[0]) if old else None,
        new_value={"app_id": app_id, **data},
    )
    return {"app_id": app_id, **data}
