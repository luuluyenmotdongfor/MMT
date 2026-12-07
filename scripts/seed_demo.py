"""Idempotent, clearly labeled sample reports for an existing parent account.

Run after creating a parent login: python scripts/seed_demo.py --username parent.
Creates no consent receipt or usable device token. Only neutral .example domains.
"""
import argparse
from datetime import date, timedelta, datetime, timezone
import hashlib
import os
from pathlib import Path
import sys
import time
from uuid import uuid5, NAMESPACE_URL

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.runtime_keys import environment
from shared.common import today
from shared.crypto import encrypt
from server.database import create_database


def seed(c, username):
    owner=c.execute("SELECT id FROM users WHERE username=? AND role='parent' AND enabled=1",(username,)).fetchone()
    if not owner:
        raise ValueError('Tạo tài khoản phụ huynh trước khi seed demo.')
    oid=owner['id'];cid=str(uuid5(NAMESPACE_URL,oid+':demo-child'));did=str(uuid5(NAMESPACE_URL,oid+':demo-device'))
    c.execute('INSERT OR IGNORE INTO children(id,owner_id,display_name,age_band,created) VALUES(?,?,?,?,?)',
              (cid,oid,encrypt('[DEMO] Bé An',f'children:{cid}:name'),'7-11',time.time()))
    c.execute("""INSERT OR IGNORE INTO devices(id,name,token_hash,created,owner_id,child_id,
               measurement_mode,needs_reenroll) VALUES(?,?,?,?,?,?,'demo',1)""",
              (did,encrypt('[DEMO] Máy mẫu',f'devices:{did}:name'),hashlib.sha256(did.encode()).hexdigest(),time.time(),oid,cid))
    c.execute('INSERT OR IGNORE INTO policy_revisions VALUES(?,?,1,?)',(f'{did}:1',did,time.time()))
    for offset in range(7):
        day=(date.fromisoformat(today())-timedelta(days=offset)).isoformat()
        c.execute('INSERT OR IGNORE INTO usage VALUES(?,?,?)',(did,day,1800+offset*210))
        for index in range(10):
            name=f'demo-app-{index+1:02d}.exe';aid=hashlib.sha256(name.encode()).hexdigest()
            c.execute('INSERT OR IGNORE INTO applications VALUES(?,?,?,?,?,?)',
                      (did,aid,name,'','',time.time()))
            c.execute('INSERT OR IGNORE INTO application_usage VALUES(?,?,?,?)',
                      (did,aid,day,360-index*20+offset*5))
        for index in range(12):
            domain=f'education-{index+1:03d}.example'
            key=str(uuid5(NAMESPACE_URL,did+day+domain))
            stamp=datetime.fromisoformat(day+'T12:00:00+00:00').isoformat()
            c.execute('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?)',
                      (stamp,did,cid,'domain_query',encrypt(domain,f'event:{did}:{key}'),0,f'{did}:1',key))
    return did


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--username',default='parent')
    args=parser.parse_args()
    os.environ.update(environment(Path(__file__).resolve().parents[1]/'data/secrets'))
    db=create_database()
    with db.connect(write=True) as c:
        did=seed(c,args.username)
    print('Đã seed dữ liệu mẫu [DEMO], thiết bị không có token:',did)


if __name__=='__main__':main()
