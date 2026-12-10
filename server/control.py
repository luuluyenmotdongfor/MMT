"""Durable, device-scoped lock commands. Only the fixed 'lock' operation exists."""

import time
import sqlite3

from fastapi import HTTPException

PENDING = ("queued", "warning", "cancel_requested", "requested")
EXECUTED = ("requested", "locked", "unconfirmed")


def expire(connection):
    now = time.time()
    connection.execute(
        """UPDATE commands SET status='expired',updated=?,detail='Lệnh đã quá 120 giây.'
        WHERE status IN ('queued','warning','cancel_requested') AND expires<=?""",
        (now, now),
    )
    connection.execute(
        """UPDATE commands SET status='unconfirmed',updated=?,detail='Chưa nhận xác nhận khóa từ agent.'
        WHERE status='requested' AND updated<?""",
        (now, now - 30),
    )


from server.audit import audit


def create(connection, device_id, command_id, owner_id):
    from server.access import own_device

    device = own_device(connection, device_id, owner_id)
    expire(connection)
    known = connection.execute(
        "SELECT c.* FROM commands c JOIN devices d ON d.id=c.device_id WHERE c.id=? AND d.owner_id=?",
        (command_id, owner_id),
    ).fetchone()
    if known:
        if known["device_id"] != device_id:
            raise HTTPException(409, "Mã lệnh đã được dùng cho thiết bị khác.")
        return dict(known)  # Retry the same ID never creates another lock.
    device = connection.execute(
        "SELECT * FROM devices WHERE id=? AND owner_id=?", (device_id, owner_id)
    ).fetchone()
    if not device:
        raise HTTPException(404, "Không tìm thấy thiết bị.")
    if (
        device["measurement_mode"] != "windows"
        or not device["control_ready"]
        or not device["last_seen"]
        or time.time() - device["last_seen"] >= 125
    ):
        raise HTTPException(
            409, "Agent Windows chưa sẵn sàng nhận lệnh. Kiểm tra trạng thái thiết bị."
        )
    if connection.execute(
        "SELECT 1 FROM commands WHERE device_id=? AND status IN (?,?,?,?)",
        (device_id, *PENDING),
    ).fetchone():
        raise HTTPException(409, "Thiết bị đang có một lệnh chờ xử lý.")
    now = time.time()
    try:
        connection.execute(
            "INSERT INTO commands(id,device_id,status,created,expires,updated,detail) VALUES(?,?,?,?,?,?,?)",
            (
                command_id,
                device_id,
                "queued",
                now,
                now + 120,
                now,
                "Chờ agent nhận lệnh.",
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "Mã lệnh đã được dùng. Tạo mã mới.") from exc
    audit(connection, device_id, "lock_queued", command_id)
    return dict(
        connection.execute(
            "SELECT c.* FROM commands c JOIN devices d ON d.id=c.device_id WHERE c.id=? AND d.owner_id=?",
            (command_id, owner_id),
        ).fetchone()
    )


def cancel(connection, command_id, owner_id):
    expire(connection)
    row = connection.execute(
        "SELECT c.* FROM commands c JOIN devices d ON d.id=c.device_id WHERE c.id=? AND d.owner_id=?",
        (command_id, owner_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy lệnh.")
    if row["status"] in ("cancel_requested", "cancelled"):
        return {"status": row["status"]}
    if row["status"] not in ("queued", "warning"):
        raise HTTPException(
            409,
            "Lệnh đã xử lý hoặc hết hạn; không thể thu hồi yêu cầu khóa đã gửi Windows.",
        )
    connection.execute(
        "UPDATE commands SET status='cancel_requested',updated=? WHERE id=? AND device_id IN (SELECT id FROM devices WHERE owner_id=?)",
        (time.time(), command_id, owner_id),
    )
    audit(
        connection,
        row["device_id"],
        "cancel_requested",
        old_value={"status": row["status"]},
        new_value={"status": "cancel_requested", "command_id": command_id},
    )
    return {"status": "cancel_requested"}


def accept_results(connection, device_id, results):
    for result in results:
        row = connection.execute(
            "SELECT * FROM commands WHERE id=? AND device_id=?",
            (str(result.id), device_id),
        ).fetchone()
        if not row:
            raise HTTPException(409, "Kết quả lệnh không thuộc thiết bị này.")
        old, new = row["status"], result.status
        # A late warning cannot resurrect a terminal/cancelled command. A native
        # result may arrive after cancellation/expiry: report what actually happened.
        if row['action'] != 'lock' or old == "locked" or (
            old in EXECUTED and new not in ("locked", "unconfirmed")
        ):
            continue
        if new == "warning" and old != "queued":
            continue
        if (
            old in ("cancelled", "expired", "failed", "cancel_requested")
            and new == "warning"
        ):
            continue
        if old in ("cancelled", "expired", "failed") and new not in EXECUTED:
            continue
        if old != new:
            connection.execute(
                "UPDATE commands SET status=?,detail=?,updated=? WHERE id=?",
                (new, result.detail, time.time(), str(result.id)),
            )
            audit(
                connection,
                device_id,
                "lock_" + new,
                old_value={"status": old},
                new_value={"status": new, "command_id": str(result.id)},
            )


def for_device(connection, device_id):
    return [
        dict(row)
        for row in connection.execute(
            "SELECT * FROM commands WHERE device_id=? AND action='lock' ORDER BY created DESC LIMIT 20",
            (device_id,),
        )
    ]


def acknowledge_urgent(connection, device_id, command_id, ok):
    row = connection.execute("SELECT status,action FROM commands WHERE id=? AND device_id=?", (command_id,device_id)).fetchone()
    if not row or row['status'] not in ('queued','requested'):
        return False
    if not ok:
        status, detail = 'failed', 'Tray từ chối hoặc mất kết nối.'
    elif row['action'] == 'lock':
        status, detail = 'requested', 'Đã gửi yêu cầu khóa tới Windows.'
    else:
        status, detail = 'applied', 'Agent đã đồng bộ chính sách.'
    if row['status'] == status:
        return True
    connection.execute("UPDATE commands SET status=?,detail=?,updated=? WHERE id=? AND device_id=?",
                       (status,detail,time.time(),command_id,device_id))
    audit(connection,device_id,'urgent_'+row['action']+'_'+status,
          old_value={'status':row['status']},new_value={'status':status,'command_id':command_id})
    return True
