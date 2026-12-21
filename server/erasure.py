"""Two-phase child erasure: server clears first; agent must ACK wipe before ingest."""
import time
from fastapi import HTTPException
from shared.crypto import encrypt
from server.access import own_child
from server.audit import audit
from server.policies import bump


def pending(c, device_id):
    row = c.execute('SELECT generation,ack_at FROM erase_jobs WHERE device_id=?', (device_id,)).fetchone()
    return row and row['ack_at'] is None


def erase_child(c, child_id, owner_id):
    own_child(c, child_id, owner_id)
    c.execute('DELETE FROM audit_logs WHERE child_id=? AND owner_id=?',(child_id,owner_id))
    device_ids = [r['id'] for r in c.execute('SELECT id FROM devices WHERE child_id=? AND owner_id=?',
                                               (child_id, owner_id)).fetchall()]
    for did in device_ids:
        c.execute('DELETE FROM events WHERE device_id=?', (did,))
        for table in ('application_usage','app_grants','application_rules','exception_actions',
                      'requests','commands','allowances','usage','control_audit','audit_events',
                      'pair_codes','consent_receipts','audit_logs','clock_alert_receipts'):
            c.execute(f'DELETE FROM {table} WHERE device_id=?', (did,))
        c.execute('DELETE FROM pair_codes WHERE target_device_id=?',(did,))
        c.execute('DELETE FROM applications WHERE device_id=?', (did,))
        c.execute('DELETE FROM policy_revisions WHERE device_id=?', (did,))
        c.execute("""UPDATE devices SET name=?,daily_seconds=86400,weekday_seconds=86400,
                   weekend_seconds=86400,lock_on_limit=0,schedule_policy='{}',web_policy='{}',
                   family_policy=?,exception_policy='{}',transparency='{}',dns_status='{}',
                   control_status='',activity_state='unknown',last_seen=NULL WHERE id=? AND owner_id=?""",
                  (encrypt('Máy của con', f'devices:{did}:name'), encrypt('{}', f'devices:{did}:family'), did, owner_id))
        bump(c, did, owner_id)
        c.execute("""INSERT INTO erase_jobs(device_id,generation,created,ack_at) VALUES(?,1,?,NULL)
                   ON CONFLICT(device_id) DO UPDATE SET generation=generation+1,created=excluded.created,ack_at=NULL""",
                  (did,time.time()))
        audit(c,did,'child_data_erased',new_value={'erasure_pending':True})
    c.execute('DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE child_id=? AND owner_id=?)',
              (child_id,owner_id))
    c.execute("DELETE FROM users WHERE role='child-view' AND child_id=? AND owner_id=?", (child_id,owner_id))
    c.execute('UPDATE children SET display_name=?,age_band=? WHERE id=? AND owner_id=?',
              (encrypt('Hồ sơ đã xóa',f'children:{child_id}:name'),'custom',child_id,owner_id))
    c.execute('INSERT OR REPLACE INTO erased_children(child_id,erased_at) VALUES(?,?)',
              (child_id, time.time()))
    return {'ok':True,'devices_pending':len(device_ids)}


def require_ack(c, device_id):
    if pending(c,device_id):
        raise HTTPException(409,'Dữ liệu đã xóa trên server; agent phải xóa cache trước khi gửi lại.')
