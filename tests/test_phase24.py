"""Stage 2.4: shared reporting, DoH, retention and server-first erasure."""
from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
from contextlib import closing
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from agent.core import Agent
from agent.dns_guard import check_dns
from shared.common import today
from shared.common import VIETNAM
from shared.retention import cleanup
from shared.web import decision, default_web_policy, DOH_ENDPOINTS, DOH_CANARY, SAFETY_DOMAINS
from server import reports
from server.security_routes import report_scope
from server.database import create_database
from server.erasure import erase_child, require_ack
from fastapi import HTTPException
from shared.crypto import encrypt
from tests.integration.secure_network import SecureLab
from scripts.seed_demo import seed
from scripts.benchmark_m4 import quantile


class Phase24Units(unittest.TestCase):
    def test_benchmark_quantiles_use_at_least_thirty_samples(self):
        values=list(range(1,31))
        self.assertEqual(quantile(values,.5),16)
        self.assertEqual(quantile(values,.95),29)

    def test_doh_canary_and_endpoints_preserve_safety(self):
        policy=default_web_policy('7-11')
        for domain in (*DOH_ENDPOINTS,DOH_CANARY):
            with self.subTest(domain=domain):
                self.assertEqual(decision(domain,policy)[0],'block')
        for domain in SAFETY_DOMAINS:
            self.assertEqual(decision(domain,{**policy,'default_action':'block'})[0],'allow')
        self.assertEqual(decision(DOH_CANARY,{}),('allow','disabled'))

    def test_dns_drift_probe(self):
        self.assertEqual(check_dns(lambda:['127.0.0.1']), '')
        self.assertIn('không trỏ',check_dns(lambda:['8.8.8.8']))
        self.assertEqual(check_dns(lambda:None),'')
        from agent.dns_guard import windows_dns_servers
        fake=type('Result',(),{'stdout':'"127.0.0.1"'})()
        with patch('agent.dns_guard.os.name','nt'),patch('agent.dns_guard.subprocess.run',return_value=fake) as run:
            self.assertEqual(windows_dns_servers(),['127.0.0.1'])
        cmd=run.call_args.args[0][-1]
        self.assertIn("Status -eq 'Up'",cmd)
        self.assertIn('InterfaceIndex -in $up',cmd)

    def test_report_export_and_owner_sql(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MMT_SERVER_DB':str(Path(tmp)/'s.db')}):
            db=create_database()
            with db.connect(write=True) as c:
                for owner,child,device in [('p','c','d'),('q','e','f')]:
                    c.execute('INSERT INTO users(id,username,role,password_hash,owner_id,created) VALUES(?,?,\'parent\',\'!\',?,0)',(owner,owner,owner))
                    c.execute('INSERT INTO children VALUES(?,?,?,\'7-11\',0)',(child,owner,child))
                    c.execute('INSERT INTO devices(id,name,token_hash,created,owner_id,child_id) VALUES(?,?,?,?,?,?)',
                              (device,device,device,0,owner,child))
                    c.execute('INSERT INTO usage VALUES(?,?,?)',(device,today(),123 if owner=='p' else 999))
                c.execute("UPDATE devices SET measurement_mode='windows' WHERE id='d'")
                first_day = date.fromisoformat(today()) - timedelta(days=6)
                midnight = datetime.combine(first_day, datetime.min.time(), VIETNAM).astimezone(timezone.utc)
                c.execute("INSERT INTO policy_revisions VALUES('d:1','d',1,0)")
                for i, ts in enumerate((midnight, midnight-timedelta(seconds=1))):
                    c.execute("INSERT INTO events VALUES(?, 'd','c','blocked_app',NULL,0,'d:1',?)",
                              (ts.isoformat(), str(i)))
                data=reports.summary(c,'p','c','windows')
                self.assertEqual(data['blocked_count'], 1)
                self.assertEqual(data['weeks'][-1]['seconds'], 123)
                self.assertEqual(reports.summary(c,'p','c','demo')['blocked_count'], 0)
                with self.assertRaises(HTTPException):
                    report_scope(c,{'role':'parent','owner_id':'p'},'e')
                with self.assertRaises(HTTPException):
                    report_scope(c,{'role':'child-view','owner_id':'p','child_id':'c'},'e')
            self.assertEqual(data['today_seconds'],123)
            self.assertEqual(data['week_seconds'],123)
            self.assertTrue(reports.pdf_bytes(data).startswith(b'%PDF-1.4'))
            self.assertIn('123',reports.csv_bytes(data).decode('utf-8-sig'))

    def test_demo_seed_idempotent_and_has_no_usable_token(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'MMT_SERVER_DB':str(Path(tmp)/'s.db')}):
            db=create_database()
            with db.connect(write=True) as c:
                c.execute("INSERT INTO users(id,username,role,password_hash,owner_id,created) VALUES('p','parent','parent','!','p',0)")
                self.assertEqual(seed(c,'parent'),seed(c,'parent'))
                report=reports.summary(c,'p',None)
                self.assertEqual(len(report['top_apps']),10)
                self.assertEqual(len(report['top_domains']),10)
                self.assertEqual(c.execute('SELECT COUNT(*) FROM device_tokens').fetchone()[0],0)

    def test_ninety_day_event_cleanup_handles_utc_z(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'MMT_SERVER_DB':str(Path(tmp)/'s.db')}):
            db=create_database()
            with db.connect(write=True) as c:
                c.execute("INSERT INTO users(id,username,role,password_hash,owner_id,created) VALUES('p','p','parent','!','p',0)")
                c.execute("INSERT INTO children VALUES('c','p','Kid','7-11',0)")
                c.execute("INSERT INTO devices(id,name,token_hash,created,owner_id,child_id) VALUES('d','Kid','hash',0,'p','c')")
                c.execute("INSERT INTO policy_revisions VALUES('d:1','d',1,0)")
                now=datetime.now(VIETNAM)
                for days in (89,90):
                    at=(now-timedelta(days=days)).astimezone(timezone.utc).isoformat().replace('+00:00','Z')
                    c.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?)',
                              (at,'d','c','quota_warning',None,0,'d:1',str(days)))
            cleanup(db,'server',now)
            with db.connect() as c:
                self.assertEqual([r[0] for r in c.execute('SELECT idempotency_key FROM events')],['89'])

    def test_erase_parent_child_fk_and_local_outbox(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'MMT_SERVER_DB':str(Path(tmp)/'s.db')}):
            db=create_database()
            with db.connect(write=True) as c:
                c.execute("INSERT INTO users(id,username,role,password_hash,owner_id,created) VALUES('p','p','parent','!', 'p',0)")
                c.execute("INSERT INTO children VALUES('c','p','Kid','7-11',0)")
                c.execute("INSERT INTO devices(id,name,token_hash,created,owner_id,child_id) VALUES('d','Kid','hash',0,'p','c')")
                c.execute('INSERT INTO usage VALUES(?,?,?)',('d',today(),50))
                with self.assertRaises(HTTPException):
                    erase_child(c,'c','other')
                result=erase_child(c,'c','p')
                self.assertEqual(result['devices_pending'],1)
                self.assertEqual(c.execute("SELECT COUNT(*) FROM usage WHERE device_id='d'").fetchone()[0],0)
                with self.assertRaises(HTTPException):require_ack(c,'d')
            agent=Agent(Path(tmp)/'agent.db','http://127.0.0.1:8000')
            with agent.db.connect(write=True) as c:
                agent.put(c,'identity',{'device_id':'d','name':'Kid'})
                agent.put(c,'policy',{'child_name':'Kid'})
                c.execute('INSERT INTO usage VALUES(?,?)',(today(),50))
                c.execute('INSERT INTO outbox(id,day,minutes,reason,status,created) VALUES(?,?,?,?,?,?)',
                          (str(uuid4()),today(),5,'old','queued',time.time()))
            agent.erase_local()
            with agent.db.connect() as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM outbox').fetchone()[0],0)
                self.assertEqual(c.execute('SELECT COUNT(*) FROM usage').fetchone()[0],0)
                self.assertEqual(agent.get(c,'identity')['name'],'Máy của con')
                self.assertEqual(agent.get(c,'policy',{}),{})


class ErasureIntegration(unittest.TestCase):
    def test_offline_outbox_never_resurrects_after_parent_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=SecureLab(tmp)
            try:
                lab.start('server')
                parent=lab.parent
                session=parent.call('/api/setup','POST',{'password':'coursework-pass-123'})
                parent.csrf=session['csrf']
                pair=parent.pair_code('Con thử nghiệm')
                with patch.dict(os.environ,{'MMT_SERVER_CA':str(lab.ca),
                            'MMT_SERVER_CERT_SHA256':lab.environment['MMT_SERVER_CERT_SHA256']}):
                    agent=Agent(Path(tmp)/'agent.db',parent.url)
                    agent.pair(pair['code'],True)
                    with agent.db.connect() as c:
                        did=agent.get(c,'identity')['device_id']
                    agent.add_event('domain_query','lesson.education-001.example')
                    agent.add_event('blocked_domain','games-001.example')
                    # One unreadable local record must not block policy or valid events.
                    with agent.db.connect(write=True) as c:
                        c.execute('INSERT INTO event_outbox(idempotency_key,payload,created) VALUES(?,?,?)',
                                  ('damaged-fixture', 'unreadable', time.time()))
                    self.assertTrue(agent.sync())
                    with agent.db.connect() as c:
                        held = c.execute('SELECT idempotency_key,retry_after FROM event_outbox').fetchall()
                    self.assertEqual([r['idempotency_key'] for r in held], ['damaged-fixture'])
                    self.assertGreater(held[0]['retry_after'], time.time())
                    report=parent.call('/api/reports/summary')
                    self.assertEqual(report['top_domains'][0]['subject'],'education-001.example')
                    self.assertEqual(report['blocked_count'],1)
                    request_id=agent.add_request(5,'Xin học thêm')
                    agent.sync()
                    parent.call(f'/api/parent/requests/{request_id}/decision','POST',
                                {'approved':True,'feedback':'Con lưu bài rồi nghỉ nhé.'})
                    agent.sync()
                    self.assertEqual(agent.snapshot()['requests'][0]['feedback'],'Con lưu bài rồi nghỉ nhé.')
                    agent.add_request(5,'Bài tập chưa xong')
                    child_id=parent.call('/api/parent/overview')['devices'][0]['child_id']
                    result=parent.call(f'/api/parent/children/{child_id}/data','DELETE',{})
                    self.assertEqual(result['devices_pending'],1)
                    overview_after_delete=parent.call('/api/parent/overview')
                    self.assertEqual(overview_after_delete['devices'],[])
                    self.assertEqual(overview_after_delete['children'],[])
                    self.assertEqual(parent.call('/api/parent/children')['items'],[])
                    with agent.db.connect() as c:
                        self.assertEqual(c.execute("SELECT COUNT(*) FROM outbox WHERE status='queued'").fetchone()[0],1)
                    agent.sync()
                    self.assertFalse(agent.snapshot()['paired'])
                    overview_after_sync=parent.call('/api/parent/overview')
                    self.assertEqual(overview_after_sync['devices'],[])
                    self.assertEqual(overview_after_sync['children'],[])
                    self.assertEqual(parent.call('/api/parent/children')['items'],[])
                    with closing(sqlite3.connect(lab.environment['MMT_SERVER_DB'])) as c, c:
                        self.assertEqual(c.execute('SELECT COUNT(*) FROM requests WHERE device_id=?',(did,)).fetchone()[0],0)
                        self.assertIsNotNone(c.execute('SELECT ack_at FROM erase_jobs WHERE device_id=?',(did,)).fetchone()[0])
                    self.assertEqual(agent.snapshot()['requests'],[])
            finally:
                lab.close()

    def test_removed_device_can_finish_requested_wipe_after_lost_ack(self):
        from agent.core import AgentError
        with tempfile.TemporaryDirectory() as tmp:
            lab = SecureLab(tmp)
            try:
                lab.start('server')
                parent = lab.parent
                parent.csrf = parent.call('/api/setup', 'POST', {'password':'coursework-pass-123'})['csrf']
                with patch.dict(os.environ, {'MMT_SERVER_CA':str(lab.ca),
                        'MMT_SERVER_CERT_SHA256':lab.environment['MMT_SERVER_CERT_SHA256']}):
                    agent = Agent(Path(tmp)/'agent.db', parent.url)
                    agent.pair(parent.pair_code('Con')['code'], True)
                    device = parent.call('/api/parent/overview')['devices'][0]
                    parent.call('/api/parent/devices/'+device['id'], 'DELETE', {})
                    parent.call('/api/parent/children/'+device['child_id']+'/data', 'DELETE', {})
                    original_http = agent.http
                    def lose_ack(route, payload=None, **kwargs):
                        result = original_http(route, payload, **kwargs)
                        if route.endswith('/receipt') and payload['generation']:
                            raise AgentError('Lost ACK')
                        return result
                    # The wipe-only channel also works while the tray is absent.
                    from agent.tray_gate import TrayGate
                    agent.gate = TrayGate()
                    with patch.object(agent, 'http', side_effect=lose_ack):
                        agent.sync()
                    with agent.db.connect() as c:
                        self.assertEqual(agent.get(c, 'identity')['erasure_generation'], 1)
                        self.assertEqual(agent.get(c, 'policy', {}), {})
                    agent.sync()
                    with agent.db.connect() as c:
                        self.assertEqual(agent.get(c, 'identity', {}), {})
            finally:
                lab.close()

    def test_parent_password_uninstall_revokes_device_and_clears_local_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=SecureLab(tmp)
            try:
                lab.start('server')
                parent=lab.parent
                session=parent.call('/api/setup','POST',{'password':'coursework-pass-123'})
                parent.csrf=session['csrf']
                code=parent.pair_code('Con thử gỡ')['code']
                with patch.dict(os.environ,{'MMT_SERVER_CA':str(lab.ca),
                            'MMT_SERVER_CERT_SHA256':lab.environment['MMT_SERVER_CERT_SHA256']}):
                    agent=Agent(Path(tmp)/'agent.db',parent.url)
                    agent.pair(code,True)
                    with agent.db.connect() as c: token=agent.get(c,'identity')['access_token']
                    parent.call('/api/agent/uninstall/authorize','POST',{'password':'sai'},token=token,status=401)
                    agent.authorize_uninstall('coursework-pass-123')
                    with agent.db.connect() as c:
                        self.assertGreater(agent.get(c,'uninstall_authorized_until'),time.time())
                        self.assertEqual(agent.get(c,'policy',{}),{})
                    parent.call('/api/agent/erasure',token=token,status=401)
                    self.assertTrue(any(r['action']=='authorized_uninstall' for r in
                                        parent.call('/api/parent/audit')['items']))
            finally:
                lab.close()


if __name__=='__main__':unittest.main()
