"""Real HTTPS/WSS urgent command and policy refresh roundtrip."""
import asyncio
import os
from contextlib import closing
import sqlite3
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from agent.core import Agent
from agent.enforcement import Enforcer
from agent.push import watch
from tests.integration.secure_network import SecureLab


class VisibleNotice:
    ready = True
    error = ''
    def send(self, payload):
        self.payload = payload
    def acknowledged(self, notice_id):
        return True
    def poll_events(self):
        return []


class UrgentRoundtrip(unittest.TestCase):
    def test_lock_add_time_and_release_ack_within_five_seconds(self):
        with tempfile.TemporaryDirectory() as folder:
            lab = SecureLab(folder)
            try:
                lab.start('server')
                parent = lab.parent
                session = parent.call('/api/setup', 'POST', {'password':'coursework-pass-123'})
                parent.csrf = session['csrf']
                code = parent.pair_code('Trẻ thử nghiệm')['code']
                with patch.dict(os.environ, {'MMT_SERVER_CA':str(lab.ca),
                        'MMT_SERVER_CERT_SHA256':lab.environment['MMT_SERVER_CERT_SHA256']}):
                    agent = Agent(Path(folder)/'agent.db', parent.url, mode='windows', activity=object())
                    calls=[]
                    agent.enforcer=Enforcer(agent, VisibleNotice(), lambda:calls.append(time.monotonic()))
                    agent.activity_state='active'
                    agent.pair(code, True)
                    with agent.db.connect() as c:
                        device_id=agent.get(c,'identity')['device_id']
                    calls_http=[]
                    original_http=agent.http
                    def traced(route,*args,**kwargs):
                        calls_http.append(route)
                        return original_http(route,*args,**kwargs)
                    agent.http=traced
                    from datetime import date, timedelta
                    from shared.common import today
                    with agent.db.connect(write=True) as c:
                        for i in range(90):
                            day = date.fromisoformat(today()) - timedelta(days=i)
                            c.execute('INSERT OR REPLACE INTO usage VALUES(?,?)', (day.isoformat(), 1))
                    self.assertTrue(agent.sync())
                    with closing(sqlite3.connect(lab.environment['MMT_SERVER_DB'])) as c:
                        self.assertEqual(c.execute('SELECT COUNT(*) FROM usage WHERE device_id=?', (device_id,)).fetchone()[0], 90)
                    self.assertNotIn('/api/agent/policy',calls_http)
                    parent.call(f'/api/parent/devices/{device_id}/policy','PUT',
                                {'weekday_minutes':120,'weekend_minutes':180})
                    agent.sync()
                    self.assertEqual(calls_http.count('/api/agent/policy'),1)
                    family_route = f'/api/parent/devices/{device_id}/family'
                    profile = parent.call('/api/parent/overview')['devices'][0]['family_policy']
                    profile = {k:profile[k] for k in ('child_name', 'age_band', 'group_limits') if k in profile}
                    for age in ('7-11', 'custom'):
                        parent.call(family_route, 'PUT', {**profile, 'age_band':age})
                    self.assertTrue(parent.call('/api/parent/overview')['devices'][0]['web_policy']['safe_search'])
                    agent.sync()
                    calls_http.clear()
                    # An online device must renew its signed 72h lease even if
                    # parents have not edited a rule since enrollment.
                    with closing(sqlite3.connect(lab.environment['MMT_SERVER_DB'])) as c, c:
                        c.execute('UPDATE policy_revisions SET changed_at=? WHERE device_id=?',
                                  (time.time()-86401,device_id))
                    agent.sync()
                    self.assertEqual(calls_http.count('/api/agent/policy'),1)
                    # Clock rollback reported on heartbeat records a server audit alert (deduplicated).
                    from datetime import datetime, timedelta, timezone
                    old_client_time=(datetime.now(timezone.utc)-timedelta(hours=3)).isoformat()
                    parent.call('/api/agent/heartbeat','POST',
                        {'policy_version':agent.get_policy_version(),'client_time':old_client_time,'clock_anomaly':True},
                        headers={'Authorization':f'Bearer {agent.access_identity()["access_token"]}'})
                    parent.call('/api/agent/heartbeat','POST',
                        {'policy_version':agent.get_policy_version(),'client_time':old_client_time,'clock_anomaly':True},
                        headers={'Authorization':f'Bearer {agent.access_identity()["access_token"]}'})
                    audit_rows=parent.call(f'/api/parent/audit?device_id={device_id}')['items']
                    tampered=[r for r in audit_rows if r['action']=='clock_tampered']
                    self.assertEqual(len(tampered),1)
                    self.assertLess(tampered[0]['new_value']['drift_seconds'],-10000)
                    parent_edits=[r for r in audit_rows if r['role']=='parent']
                    self.assertTrue(any(r.get('actor_name') for r in parent_edits))

                    async def exercise():
                        wake=asyncio.Event()
                        task=asyncio.create_task(watch(agent,wake))
                        try:
                            for _ in range(100):
                                if agent.transport=='websocket':break
                                await asyncio.sleep(.05)
                            self.assertEqual(agent.transport,'websocket')
                            for action in ('lock','add_time','unlock'):
                                command_id=str(uuid4())
                                begin=time.monotonic()
                                result=await asyncio.to_thread(parent.call,
                                    f'/api/parent/devices/{device_id}/urgent','POST',
                                    {'id':command_id,'action':action})
                                self.assertEqual(result['status'],'queued')
                                expected = 'requested' if action == 'lock' else 'applied'
                                for _ in range(100):
                                    rows=(await asyncio.to_thread(parent.call,'/api/parent/overview'))['commands']
                                    current=next(r for r in rows if r['id']==command_id)
                                    if current['status'] in (expected,'failed'):break
                                    await asyncio.sleep(.03)
                                self.assertEqual(current['status'],expected)
                                self.assertLess(time.monotonic()-begin,5)
                            self.assertEqual(len(calls),1)
                            self.assertGreaterEqual(agent.snapshot()['bonus_seconds'],900)
                            self.assertGreater(agent.snapshot()['break_until'],time.time())
                            agent.sync()
                            with closing(sqlite3.connect(lab.environment['MMT_SERVER_DB'])) as c:
                                count = c.execute("SELECT COUNT(*) FROM events WHERE device_id=? AND type='override_granted'",
                                                  (device_id,)).fetchone()[0]
                                self.assertEqual(count, 2)
                        finally:
                            task.cancel()
                            await asyncio.gather(task,return_exceptions=True)

                    asyncio.run(exercise())
            finally:
                lab.close()


if __name__ == '__main__': unittest.main()
