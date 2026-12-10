"""Audit is operational data, distinct from the seven-field child activity event."""

from contextvars import ContextVar
import time
from shared.crypto import seal_json, open_json, encrypt, decrypt

context = ContextVar(
    "audit_context",
    default={"actor": "system", "role": "system", "ip": "local", "owner_id": None},
)


def audit(
    connection,
    device_id,
    action,
    detail="",
    *,
    old_value=None,
    new_value=None,
    actor=None,
    role=None,
    owner_id=None,
    child_id=None,
):
    ctx = context.get()
    if device_id:
        d = connection.execute(
            "SELECT owner_id,child_id FROM devices WHERE id=?", (device_id,)
        ).fetchone()
        if d:
            owner_id, child_id = d["owner_id"], d["child_id"]
    owner_id = owner_id or ctx.get("owner_id")
    at = time.time()
    idx = connection.execute(
        """INSERT INTO audit_logs(owner_id,device_id,child_id,actor,role,timestamp,ip_address,action,old_value,new_value)
      VALUES(?,?,?,?,?,?,?,?,'','')""",
        (
            owner_id,
            device_id,
            child_id,
            actor or ctx["actor"],
            role or ctx["role"],
            at,
            ctx["ip"],
            action,
        ),
    ).lastrowid
    connection.execute(
        "UPDATE audit_logs SET old_value=?,new_value=?,ip_address=? WHERE id=?",
        (
            seal_json(old_value, f"audit:{idx}:old"),
            seal_json(
                new_value if new_value is not None else {"detail": detail},
                f"audit:{idx}:new",
            ),
            encrypt(ctx["ip"], f"audit:{idx}:ip"),
            idx,
        ),
    )
    # Sanitized compatibility counters for 0.6 diagnostics. No values/secrets/paths.
    if device_id:
        connection.execute(
            "INSERT INTO control_audit(device_id,action,detail,at) VALUES(?,?,?,?)",
            (device_id, action, "See audit_logs", at),
        )


def child_entries(connection, owner_id, child_id, limit, offset=0):
    rows = connection.execute('''SELECT a.*, u.username AS actor_name FROM audit_logs a
        LEFT JOIN users u ON u.id=a.actor AND u.owner_id=a.owner_id
        WHERE a.owner_id=? AND a.child_id=? ORDER BY a.id DESC LIMIT ? OFFSET ?''',
        (owner_id, child_id, limit, offset))
    return [{**decode(row), 'ip_address':'hidden-for-child'} for row in rows]


def decode(row):
    r = dict(row)
    r["old_value"] = open_json(r["old_value"], f"audit:{r['id']}:old")
    r["new_value"] = open_json(r["new_value"], f"audit:{r['id']}:new")
    r["ip_address"] = decrypt(r["ip_address"], f"audit:{r['id']}:ip")
    r["at"] = r["timestamp"]
    r["detail"] = (
        r["new_value"].get("detail", "") if isinstance(r["new_value"], dict) else ""
    )
    return r
